#include "IRPedal.h"
#include "HybridReverbTail.h"
#include <json.hpp>
#include <fstream>
#include <map>
#include <mutex>
#include <cstring>

namespace pedal {
namespace {
using json=nlohmann::json;
std::filesystem::path asset(const std::filesystem::path &folder,const std::string &name) {
    const auto p=std::filesystem::u8path(name);
    if(name.empty() || p.is_absolute()) throw std::runtime_error("IR asset must be relative");
    for(const auto &part:p) if(part=="..") throw std::runtime_error("IR asset escapes pack");
    const auto path=folder/p;
    const auto resolved=std::filesystem::weakly_canonical(path),root=std::filesystem::weakly_canonical(folder);
    auto [a,b]=std::mismatch(root.begin(),root.end(),resolved.begin(),resolved.end());
    if(a!=root.end() || !std::filesystem::is_regular_file(path)) throw std::runtime_error("Missing or escaping IR asset");
    return path;
}
uint32_t u32(const unsigned char *p) { return uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24); }
uint16_t u16(const unsigned char *p) { return uint16_t(p[0])|(uint16_t(p[1])<<8); }
MorphConvolver::Impulse readMatrix(const std::filesystem::path &file,int expected) {
    std::ifstream stream(file,std::ios::binary);
    std::array<unsigned char,12> header{}; stream.read(reinterpret_cast<char*>(header.data()),header.size());
    if(!stream || std::memcmp(header.data(),"RIFF",4) || std::memcmp(header.data()+8,"WAVE",4)) throw std::runtime_error("Invalid IR WAV");
    bool format=false; std::vector<unsigned char> audio;
    while(stream) {
        std::array<unsigned char,8> chunk{}; stream.read(reinterpret_cast<char*>(chunk.data()),8);
        if(!stream) break;
        const uint32_t size=u32(chunk.data()+4);
        if(size>uint32_t(48000*180*16)) throw std::runtime_error("IR WAV chunk exceeds limit");
        if(!std::memcmp(chunk.data(),"fmt ",4)) {
            std::vector<unsigned char> fmt(size); stream.read(reinterpret_cast<char*>(fmt.data()),size);
            if(size<16) throw std::runtime_error("Invalid WAV format");
            int kind=u16(fmt.data());
            if(kind==0xfffe && size>=40) kind=int(u32(fmt.data()+24));
            format=kind==3 && u16(fmt.data()+2)==4 && u32(fmt.data()+4)==48000 && u16(fmt.data()+12)==16 && u16(fmt.data()+14)==32;
        } else if(!std::memcmp(chunk.data(),"data",4)) {
            audio.resize(size); stream.read(reinterpret_cast<char*>(audio.data()),size);
        } else stream.seekg(size,std::ios::cur);
        if(size&1) stream.seekg(1,std::ios::cur);
        if(!stream) throw std::runtime_error("Truncated IR WAV");
    }
    if(!format || audio.size()!=size_t(expected)*16) throw std::runtime_error("IR matrix format or length mismatch");
    MorphConvolver::Impulse result;
    for(auto &channel:result) channel.resize(expected);
    for(int i=0;i<expected;++i) for(int c=0;c<4;++c) {
        const auto bits=u32(audio.data()+(size_t(i)*4+c)*4);
        std::memcpy(&result[c][i],&bits,4);
        if(!std::isfinite(result[c][i])) throw std::runtime_error("Nonfinite IR sample");
    }
    return result;
}
float clean(float value,float fallback=.5f) { return std::isfinite(value)?std::clamp(value,0.f,1.f):fallback; }
struct Interval { int lo=0,hi=0; float mix=0; };
Interval interval(const std::vector<float> &axis,float value) {
    value=clean(value);
    for(int i=1;i<int(axis.size());++i) if(value<=axis[i]) return {i-1,i,(value-axis[i-1])/(axis[i]-axis[i-1])};
    return {int(axis.size()-1),int(axis.size()-1),0};
}
struct Delay {
    std::vector<float> buffer;
    int cursor=0;
    explicit Delay(int size):buffer(size){}
    float tick(float value,float distance) {
        buffer[cursor]=value;
        const int length=int(buffer.size());
        const float where=float(cursor)-std::clamp(distance,0.f,float(length-2));
        const int base=int(std::floor(where));
        const float fraction=where-float(base);
        // The clamped delay keeps base within one wrap of the ring.
        const int a=base<0?base+length:base;
        const int b=a+1==length?0:a+1;
        const float result=buffer[a]+fraction*(buffer[b]-buffer[a]);
        if(++cursor==length) cursor=0;
        return result;
    }
};
struct Pitch {
    std::array<float,8192> history{};
    int cursor=0;
    float phase=0;
    float tick(float input,float ratio) {
        history[cursor]=input;
        auto tap=[&](float p) {
            const float distance=32.f+(1.f-p)*4096.f;
            const float position=float(cursor)-distance;
            const int base=int(std::floor(position));
            const float blend=position-float(base);
            const int a=(base+16384)%8192;
            return history[a]+blend*(history[(a+1)%8192]-history[a]);
        };
        const float other=phase<.5f?phase+.5f:phase-.5f;
        const float weight=.5f-.5f*std::cos(2.f*std::numbers::pi_v<float>*phase);
        const float value=tap(phase)*weight+tap(other)*(1-weight);
        cursor=(cursor+1)%8192;
        phase+=std::max(0.f,ratio-1.f)/4096.f;
        if(phase>=1) phase-=1;
        return value;
    }
};
}

struct IRPedal::Data {
    struct Type {
        std::vector<float> decay,tone,secondary;
        int base=0; bool feedback=false;
        std::vector<float> predelay{0,1500}; float delayExponent=4.f;
        int directDelay=0; std::array<float,2> directGain{};
        bool calibratedMod=false,diffuseMod=false;
        double modRate=.27;
        std::array<float,3> modDepth{};
        HybridReverbTail::Topology late;
    };
    std::array<Type,12> types;
    MorphConvolver::Bank bank;
    std::vector<HybridReverbTail::Parameters> tails;
    float longestTail=0;
    explicit Data(int samples):bank(samples){}
};
struct IRPedal::Runtime {
    MorphConvolver convolution;
    std::unique_ptr<HybridReverbTail> tail;
    std::array<Delay,2> predelay{Delay(96002),Delay(96002)}, modulation{Delay(2048),Delay(2048)};
    std::array<Delay,2> direct{Delay(96002),Delay(96002)};
    std::array<std::array<Pitch,2>,2> pitch;
    std::array<float,128> inputL{},inputR{},wetL{},wetR{};
    std::array<std::array<float,128>,2> directOutput{};
    float smoothedDelay=0,smoothedMod=0,smoothedMix=.3f,swell=1,swellStage=1,detector=0,shimmer=0;
    bool swellGate=false;
    double phase=0;
    std::array<double,3> modPhases{};
    bool initialized=false;
    explicit Runtime(const Data &d,int type):convolution(d.bank) {
        if(!d.tails.empty())
            tail=std::make_unique<HybridReverbTail>(d.types[type].late);
    }
};
IRPedal::IRPedal()=default;
IRPedal::~IRPedal()=default;
double IRPedal::tailSeconds() const {
    if(!data) return 0.;
    const double early=double(data->bank.samples)/48000.;
    return 2.2+std::max(early,double(data->longestTail));
}
void IRPedal::load(const std::filesystem::path &folder,const std::filesystem::path &manifest,const std::function<bool(int)> &progress,int initialType) {
    auto checkpoint=[&](int count) {
        if(progress && !progress(count)) throw std::runtime_error("Loading cancelled");
    };
    checkpoint(0);
    const int targetType=std::clamp(initialType,0,11);
    std::ifstream input(manifest);
    const auto doc=json::parse(input);
    const auto version=doc.at("version");
    const bool adaptive=version==3;
    const bool hybrid=version==2 || adaptive;
    if((version!=1 && !hybrid) || doc.at("sample_rate")!=48000 || doc.at("matrix_channels")!="LL,RL,LR,RR" || doc.at("types").size()!=12)
        throw std::runtime_error("Unsupported IR bank format");
    const auto &states=doc.at("states");
    if(!states.is_array() || states.empty() || states.size()>512) throw std::runtime_error("Invalid IR bank size");
    int maximum=0;
    std::string key=std::filesystem::weakly_canonical(manifest).string()+doc.dump()+"/type="+std::to_string(targetType);
    for(const auto &s:states) {
        const int length=s.at("samples");
        if(length<32 || length>48000*(hybrid?3:180)) throw std::runtime_error("IR duration exceeds limit");
        if(s.at("type")==targetType) maximum=std::max(maximum,length);
        const auto path=asset(folder,s.at("file").get<std::string>());
        key+=std::to_string(std::filesystem::file_size(path))+std::to_string(std::filesystem::last_write_time(path).time_since_epoch().count());
    }
    static std::mutex mutex;
    static std::map<std::string,std::weak_ptr<const Data>> cache;
    std::shared_ptr<const Data> prepared;
    {
        std::lock_guard lock(mutex);
        if(auto found=cache.find(key);found!=cache.end()) prepared=found->second.lock();
    }
    // File reads and FFT preparation must not hold the process-wide cache
    // mutex: another instance must remain able to cancel or use cached data.
    if(!prepared) {
        auto next=std::make_shared<Data>(maximum);
        size_t expected=0;
        const auto ranged=[](const json &value,float lower,float upper) {
            if(!value.is_number()) throw std::runtime_error("Invalid hybrid tail value");
            const float number=value;
            if(!std::isfinite(number) || number<lower || number>upper)
                throw std::runtime_error("Hybrid tail value out of range");
            return number;
        };
        auto axis=[](const json &values) {
            if(!values.is_array() || values.empty() || values.size()>9) throw std::runtime_error("Invalid IR axis");
            std::vector<float> out=values.get<std::vector<float>>();
            for(size_t i=0;i<out.size();++i) if(!std::isfinite(out[i]) || out[i]<0 || out[i]>1 || (i && out[i]<=out[i-1])) throw std::runtime_error("Invalid IR knots");
            if(out.front()!=0 || (out.size()>1 && out.back()!=1)) throw std::runtime_error("IR axis must cover complete range");
            return out;
        };
        for(int i=0;i<12;++i) {
            const auto &t=doc.at("types").at(i);
            if(t.at("index")!=i) throw std::runtime_error("IR types must be in stable index order");
            auto &type=next->types[i];
            type.decay=axis(t.at("decay")); type.tone=axis(t.at("tone")); type.secondary=axis(t.at("secondary"));
            if(t.at("secondary_mode")!="feedback" && t.at("secondary_mode")!="predelay") throw std::runtime_error("Invalid secondary mode");
            type.feedback=t.at("secondary_mode")=="feedback"; type.base=0;
            if(hybrid) {
                const auto &late=t.at("late");
                const auto &mode=late.at("mode");
                if(!late.is_object() || late.size()!=3 || (mode!="diffuse" && mode!="echo"))
                    throw std::runtime_error("Invalid hybrid tail topology");
                type.late.echo=mode=="echo";
                type.late.scale=ranged(late.at("scale"),.35f,2.5f);
                const auto &onset=late.at("onset");
                const auto readOnset=[&](const json &sample) {
                    if(!sample.is_number_integer())
                        throw std::runtime_error("Expected an integer hybrid onset");
                    return int(ranged(sample,0,144000));
                };
                if(adaptive && onset.is_array() && onset.size()==type.decay.size()) {
                    type.late.onsets.clear();
                    for(const auto &sample:onset) type.late.onsets.push_back(readOnset(sample));
                } else {
                    type.late.onsets={readOnset(onset)};
                }
            }
            if(t.contains("modulation")) {
                const auto &mod=t.at("modulation");
                if(!mod.is_object() || mod.size()!=3 ||
                   (mod.at("shape")!="sine" && mod.at("shape")!="diffuse") ||
                   !mod.at("rate_hz").is_number() || !mod.at("depth_ms").is_array() || mod.at("depth_ms").size()!=3)
                    throw std::runtime_error("Invalid modulation calibration");
                type.modRate=mod.at("rate_hz");
                type.modDepth=mod.at("depth_ms").get<std::array<float,3>>();
                if(!std::isfinite(type.modRate) || type.modRate<.01 || type.modRate>8 || type.modDepth[0]!=0)
                    throw std::runtime_error("Invalid modulation rate or zero position");
                for(int j=0;j<3;++j) if(!std::isfinite(type.modDepth[j]) || type.modDepth[j]<0 || type.modDepth[j]>20 || (j && type.modDepth[j]<type.modDepth[j-1]))
                    throw std::runtime_error("Invalid modulation depth curve");
                type.calibratedMod=true;type.diffuseMod=mod.at("shape")=="diffuse";
            }
            if(t.contains("direct_path")) {
                const auto &direct=t.at("direct_path");
                if(!direct.at("delay_samples").is_number_integer() || !direct.at("gains").is_array() || direct.at("gains").size()!=2)
                    throw std::runtime_error("Invalid direct path");
                type.directDelay=direct.at("delay_samples");type.directGain=direct.at("gains").get<std::array<float,2>>();
                if(type.directDelay<0 || type.directDelay>96000 || std::any_of(type.directGain.begin(),type.directGain.end(),[](float g){return !std::isfinite(g) || std::abs(g)>4;}))
                    throw std::runtime_error("Invalid direct path delay or gain");
            }
            if(t.contains("predelay_ms")) {
                type.predelay=t.at("predelay_ms").get<std::vector<float>>();
                if(type.predelay.size()<2 || type.predelay.size()>33 || type.predelay.front()!=0)
                    throw std::runtime_error("Invalid predelay calibration");
                for(size_t j=0;j<type.predelay.size();++j) if(!std::isfinite(type.predelay[j]) || type.predelay[j]<0 || type.predelay[j]>2000 || (j && type.predelay[j]<type.predelay[j-1])) throw std::runtime_error("Invalid predelay times");
                if(type.predelay.size()==3 && type.predelay[1]>0 && type.predelay[2]>type.predelay[1])
                    type.delayExponent=std::log(type.predelay[1]/type.predelay[2])/std::log(.5f);
            }
            for(size_t d=0;d<type.decay.size();++d) for(size_t tone=0;tone<type.tone.size();++tone) for(size_t secondary=0;secondary<type.secondary.size();++secondary) {
                if(expected>=states.size()) throw std::runtime_error("Incomplete IR grid");
                const auto &s=states.at(expected);
                if(s.at("type")!=i || s.at("d")!=d || s.at("t")!=tone || s.at("s")!=secondary) throw std::runtime_error("IR state order differs from axes");
                HybridReverbTail::Parameters tail;
                if(hybrid) {
                    const auto &late=s.at("late");
                    if(!late.is_object() || late.size()!=3 || !late.at("t60").is_array() || late.at("t60").size()!=2
                       || !late.at("gain").is_array() || late.at("gain").size()!=2)
                        throw std::runtime_error("Invalid hybrid tail state");
                    tail.echoSamples=ranged(late.at("echo_samples"),96,HybridReverbTail::maxEchoSamples);
                    for(int band=0;band<2;++band) {
                        tail.t60[band]=ranged(late.at("t60").at(band),.05f,HybridReverbTail::maxT60);
                        tail.gain[band]=ranged(late.at("gain").at(band),0,4);
                    }
                }
                if(i==targetType) {
                    checkpoint(int(next->bank.heads.size()));
                    auto matrix=readMatrix(asset(folder,s.at("file").get<std::string>()),s.at("samples"));
                    for(int c=0;c<2;++c) if(type.directGain[c]!=0) {
                        if(type.directDelay>=int(matrix[c*3].size())) throw std::runtime_error("Direct path exceeds matrix");
                        matrix[c*3][type.directDelay]-=type.directGain[c];
                    }
                    next->bank.add(matrix);
                    if(hybrid) {
                        next->tails.push_back(tail);
                        const auto &onsets=type.late.onsets;
                        const float transit=(onsets[onsets.size()==1?0:d]+(type.late.echo?tail.echoSamples:5600.f))/48000.f;
                        next->longestTail=std::max(next->longestTail,transit+std::max(tail.t60[0],tail.t60[1]));
                    }
                    checkpoint(int(next->bank.heads.size()));
                }
                ++expected;
            }
        }
        if(expected!=states.size()) throw std::runtime_error("Unexpected IR states");
        prepared=next;
        {
            std::lock_guard lock(mutex);
            // Concurrent preparation may finish first; share that immutable
            // bank while keeping every instance's mutable history separate.
            if(auto existing=cache[key].lock()) prepared=std::move(existing);
            else cache[key]=prepared;
            for(auto it=cache.begin();it!=cache.end();) if(it->second.expired()) it=cache.erase(it); else ++it;
        }
    }
    checkpoint(int(prepared->bank.heads.size()));
    auto nextRuntime=std::make_unique<Runtime>(*prepared,targetType);
    checkpoint(int(prepared->bank.heads.size()));
    data=std::move(prepared);runtime=std::move(nextRuntime);activeType=targetType;
}

void IRPedal::process(const float *l,const float *r,float *ol,float *orr,int count,const Controls &p) {
    if(!data || !runtime || count<1 || count>128) return;
    auto &rt=*runtime;
    const int index=activeType; const auto &type=data->types[index];
    const auto d=interval(type.decay,p.decay),t=interval(type.tone,p.tone),s=interval(type.secondary,type.feedback?p.secondary:0.f);
    MorphConvolver::Selection selection;
    for(int a=0;a<2;++a) for(int b=0;b<2;++b) for(int c=0;c<2;++c) {
        const int di=a?d.hi:d.lo,ti=b?t.hi:t.lo,si=c?s.hi:s.lo;
        const float weight=(a?d.mix:1-d.mix)*(b?t.mix:1-t.mix)*(c?s.mix:1-s.mix);
        selection.add(type.base+(di*int(type.tone.size())+ti)*int(type.secondary.size())+si,weight);
    }
    rt.convolution.setSelection(selection);
    if(rt.tail) {
        rt.tail->setOnset(d.lo,d.hi,d.mix);
        HybridReverbTail::Parameters late;
        late.echoSamples=0;
        for(int i=0;i<selection.count;++i) {
            const auto [state,w]=selection.values[i];
            const auto &p=data->tails[state];
            late.echoSamples+=w*p.echoSamples;
            for(int band=0;band<2;++band) {
                late.t60[band]+=w*p.t60[band];
                late.gain[band]+=w*p.gain[band];
            }
        }
        late.echoSamples=std::clamp(late.echoSamples,96.f,float(HybridReverbTail::maxEchoSamples));
        rt.tail->set(late);
    }
    float delay=0;
    if(!type.feedback) {
        delay=type.predelay.back()*std::pow(clean(p.secondary,0),type.delayExponent)*48.f;
    }
    const float modTarget=clean(p.mod,0), mixTarget=clean(p.mix,.3f);
    if(!rt.initialized) { rt.smoothedDelay=delay; rt.smoothedMod=modTarget; rt.smoothedMix=mixTarget; rt.initialized=true; }
    const bool isSwell=index==11, isShimmer=index==3;
    const bool hasDirect=type.directGain[0]!=0 || type.directGain[1]!=0;
    // A committed type load creates a fresh Runtime. Effect-specific state
    // cannot carry over to a different type, so inactive paths need no ticks.
    for(int i=0;i<count;++i) {
        const float dryL=std::isfinite(l[i])?l[i]:0.f,dryR=std::isfinite(r[i])?r[i]:0.f;
        if(isSwell) {
            // A mid onset resets both channels. Two 0.3 s poles reproduce
            // the measured attack, which continues after note-off.
            const float amplitude=std::abs(.5f*(dryL+dryR));
            rt.detector+=(amplitude-rt.detector)*(amplitude>rt.detector?.02f:.002f);
            const bool gate=rt.detector>1.e-4f;
            if(gate && !rt.swellGate) rt.swellStage=rt.swell=0;
            rt.swellGate=gate;
            rt.swellStage+=(1.f-rt.swellStage)/14400.f;
            rt.swell+=(rt.swellStage-rt.swell)/14400.f;
        }
        const float swell=isSwell?rt.swell:1.f;
        const float shapedL=dryL*swell;
        const float shapedR=dryR*swell;
        if(hasDirect) {
            rt.directOutput[0][i]=type.directGain[0]*rt.direct[0].tick(shapedL,float(type.directDelay));
            rt.directOutput[1][i]=type.directGain[1]*rt.direct[1].tick(shapedR,float(type.directDelay));
        }
        rt.smoothedDelay+=(delay-rt.smoothedDelay)/1440.f;
        float shiftedL=0, shiftedR=0;
        if(isShimmer) {
            rt.shimmer+=(1.f-rt.shimmer)/1440.f;
            const float pitchedL=.16f*rt.pitch[0][0].tick(dryL,2)+.08f*rt.pitch[0][1].tick(dryL,4);
            const float pitchedR=.16f*rt.pitch[1][0].tick(dryR,2)+.08f*rt.pitch[1][1].tick(dryR,4);
            shiftedL=rt.shimmer*pitchedL;
            shiftedR=rt.shimmer*pitchedR;
        }
        rt.inputL[i]=rt.predelay[0].tick(shapedL+shiftedL,rt.smoothedDelay);
        rt.inputR[i]=rt.predelay[1].tick(shapedR+shiftedR,rt.smoothedDelay);
    }
    rt.convolution.process(rt.inputL.data(),rt.inputR.data(),rt.wetL.data(),rt.wetR.data(),count);
    if(rt.tail) {
        for(int i=0;i<count;++i) {
            const auto late=rt.tail->tick(rt.inputL[i],rt.inputR[i]);
            rt.wetL[i]+=late[0];
            rt.wetR[i]+=late[1];
        }
    }
    for(int i=0;i<count;++i) {
        rt.smoothedMod+=(modTarget-rt.smoothedMod)/1440.f;
        rt.smoothedMix+=(mixTarget-rt.smoothedMix)/1440.f;
        float depth=rt.smoothedMod*(index==4?48.f:96.f);
        float waveL, waveR;
        if(type.calibratedMod) {
            const float position=rt.smoothedMod*2;
            depth=48.f*(position<=1?type.modDepth[1]*position:
                type.modDepth[1]+(type.modDepth[2]-type.modDepth[1])*(position-1));
            auto wave=[&](double offset) {
                if(!type.diffuseMod) return 1.f+float(std::sin(rt.modPhases[0]+offset));
                return float(1.+.52*std::sin(rt.modPhases[0]+offset)
                    +.31*std::sin(rt.modPhases[1]+1.7+offset*1.31)
                    +.17*std::sin(rt.modPhases[2]+3.1+offset*.73));
            };
            waveL=wave(0);waveR=wave(1.2);
            constexpr std::array<double,3> ratios{1.,1.937,3.173};
            for(int j=0;j<3;++j) {
                rt.modPhases[j]+=2.*std::numbers::pi*type.modRate*ratios[j]/48000.;
                if(rt.modPhases[j]>=2.*std::numbers::pi) rt.modPhases[j]-=2.*std::numbers::pi;
            }
        } else {
            waveL=1.f+float(std::sin(rt.phase));
            waveR=1.f+float(std::sin(rt.phase+1.2));
            rt.phase+=2.*std::numbers::pi*.27/48000.;
            if(rt.phase>2.*std::numbers::pi) rt.phase-=2.*std::numbers::pi;
        }
        const float wetL=rt.directOutput[0][i]+rt.modulation[0].tick(rt.wetL[i],depth*waveL);
        const float wetR=rt.directOutput[1][i]+rt.modulation[1].tick(rt.wetR[i],depth*waveR);
        const float a=l[i]+rt.smoothedMix*(wetL-l[i]),b=r[i]+rt.smoothedMix*(wetR-r[i]);
        ol[i]=std::isfinite(a)?a:0; orr[i]=std::isfinite(b)?b:0;
    }
}
} // namespace pedal
