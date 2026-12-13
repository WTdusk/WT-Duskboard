#include "IRPedal.h"
#include <json.hpp>
#include <fstream>
#include <iostream>
#include <chrono>
#include <cstdlib>
#include <new>
#if defined(_M_X64) || defined(__SSE2__)
#include <xmmintrin.h>
#endif

namespace {
thread_local bool watch=false; size_t allocations=0;
// Match PluginProcessor::processBlock's juce::ScopedNoDenormals on Windows
// x64. Without this, tiny decaying grid weights can produce misleading timing
// spikes in this stand-alone authoring renderer during parameter sweeps.
struct AudioFloatMode {
#if defined(_M_X64) || defined(__SSE2__)
    static constexpr bool supported=true;
    unsigned previous=_mm_getcsr();
    AudioFloatMode() {_mm_setcsr(previous|0x8040u);}
    ~AudioFloatMode() {_mm_setcsr(previous);}
#else
    static constexpr bool supported=false;
#endif
};
}
void *operator new(size_t size) { if(watch) ++allocations; if(auto *p=std::malloc(size?size:1)) return p; throw std::bad_alloc(); }
void *operator new[](size_t size) { return ::operator new(size); }
void operator delete(void *p) noexcept { std::free(p); }
void operator delete[](void *p) noexcept { std::free(p); }
void operator delete(void *p,size_t) noexcept { std::free(p); }
void operator delete[](void *p,size_t) noexcept { std::free(p); }
int main(int argc,char **argv) try {
    if(argc<4 || argc>6) throw std::runtime_error("usage: PedalIRRender <asset-root> <bank.json> <new-output-folder> [stereo-input.f32 [jobs.json]]");
    const auto folder=std::filesystem::u8path(argv[1]), manifest=std::filesystem::u8path(argv[2]), out=std::filesystem::u8path(argv[3]);
    if(std::filesystem::exists(out)) throw std::runtime_error("Choose a new output folder");
    std::filesystem::create_directories(out);
    nlohmann::json bank,report; {std::ifstream f(manifest);f>>bank;}
    report["audio_denormals_flushed"]=AudioFloatMode::supported;
    std::vector<float> supplied;
    if(argc>=5) {
        std::ifstream f(std::filesystem::u8path(argv[4]),std::ios::binary|std::ios::ate);
        const auto bytes=f.tellg();
        if(bytes<=0 || bytes%8 || bytes>48000LL*120*8) throw std::runtime_error("Expected interleaved stereo float input up to 120 seconds");
        supplied.resize(size_t(bytes)/4);f.seekg(0);f.read(reinterpret_cast<char*>(supplied.data()),bytes);
        if(!f || std::any_of(supplied.begin(),supplied.end(),[](float v){return !std::isfinite(v);})) throw std::runtime_error("Invalid input audio");
    }
    const auto started=std::chrono::steady_clock::now();
    pedal::IRPedal owner;
    owner.load(folder,manifest,[](int n){if(n%12==0) std::cout<<"Loaded "<<n<<" kernels\n"<<std::flush;return true;});
    std::cout<<"Bank load seconds="<<std::chrono::duration<double>(std::chrono::steady_clock::now()-started).count()<<"\n"<<std::flush;
    nlohmann::json jobs=nlohmann::json::array();
    if(argc==6) {std::ifstream f(std::filesystem::u8path(argv[5]));nlohmann::json config;f>>config;jobs=config.at("jobs");}
    else for(int type=0;type<12;++type) jobs.push_back({{"type",type},{"id",std::to_string(type)}});
    if(!jobs.is_array() || jobs.empty() || jobs.size()>128) throw std::runtime_error("Invalid render jobs");
    std::vector<std::string> ids;
    for(const auto &job:jobs) {
        const int type=job.at("type");const std::string id=job.at("id");
        if(type<0 || type>=12 || id.empty() || id.size()>100 || id.find_first_of("/\\:.")!=std::string::npos ||
           std::find(ids.begin(),ids.end(),id)!=ids.end()) throw std::runtime_error("Invalid or repeated render job");
        ids.push_back(id);
        const auto loading=std::chrono::steady_clock::now();
        pedal::IRPedal effect;effect.load(folder,manifest,{},type);
        const double loadSeconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-loading).count();
        const auto defaults=bank["types"][type]["defaults"].get<std::vector<float>>();
        pedal::IRPedal::Controls p{type,defaults[0],defaults[2],defaults[1],defaults[3],1};
        if(!supplied.empty()) {p.secondary=0;p.mod=0;}
        for(const auto &[field,value]:std::array<std::pair<const char*,float*>,5>{{{"decay",&p.decay},{"tone",&p.tone},{"secondary",&p.secondary},{"mod",&p.mod},{"mix",&p.mix}}}) if(job.contains(field)) {
            *value=job.at(field);
            if(!std::isfinite(*value) || *value<0 || *value>1) throw std::runtime_error("Invalid render control");
        }
        std::ofstream audio(out/(id+".f32"),std::ios::binary);
        std::array<float,128> input{},inputR{},l{},r{};double energy=0,stereo=0,maxMs=0,totalMs=0;float peak=0,maxStep=0,lastL=0,lastR=0;int blocks=0;
        const int count=supplied.empty()?48000*12:int(supplied.size()/2);
        for(int pos=0;pos<count;pos+=128) {
            const int n=std::min(128,count-pos);
            if(job.value("sweep",false)) {
                // Continuous triangular turns cross every measured grid knot
                // repeatedly; different periods exercise multi-axis corners.
                auto turn=[&](double seconds,double period) {const double v=std::fmod(seconds/period,1.);return float(1.-std::abs(2.*v-1.));};
                const double seconds=double(pos)/48000;
                p.decay=turn(seconds,6);p.tone=turn(seconds,4);
                p.secondary=turn(seconds,8);p.mod=turn(seconds,5);p.mix=1;
            }
            for(int i=0;i<n;++i) {
                const double t=double(pos+i)/48000;
                input[i]=supplied.empty()?(t<2?float(.15*std::min(1.,t*100)*std::min(1.,(2-t)*100)*std::sin(2*std::numbers::pi*220*t)):0):supplied[(pos+i)*2];
                inputR[i]=supplied.empty()?input[i]:supplied[(pos+i)*2+1];
            }
            const auto before=std::chrono::steady_clock::now();watch=true;
            {AudioFloatMode floatMode;effect.process(input.data(),inputR.data(),l.data(),r.data(),n,p);}
            watch=false;const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-before).count();
            totalMs+=ms;maxMs=std::max(maxMs,ms);++blocks;
            for(int i=0;i<n;++i) {
                if(!std::isfinite(l[i]) || !std::isfinite(r[i])) throw std::runtime_error("Nonfinite output");
                energy+=double(l[i])*l[i]+double(r[i])*r[i];stereo+=double(l[i]-r[i])*(l[i]-r[i]);peak=std::max({peak,std::abs(l[i]),std::abs(r[i])});
                maxStep=std::max({maxStep,std::abs(l[i]-lastL),std::abs(r[i]-lastR)});lastL=l[i];lastR=r[i];
                audio.write(reinterpret_cast<const char*>(&l[i]),4);audio.write(reinterpret_cast<const char*>(&r[i]),4);
            }
        }
        if(!audio) throw std::runtime_error("Cannot write render audio");
        if(energy<1e-9 || allocations) throw std::runtime_error("Silent type or audio callback allocation");
        report["types"].push_back({{"type",type},{"job",job},{"load_seconds",loadSeconds},{"energy",energy},{"stereo_difference_energy",stereo},{"peak",peak},{"max_sample_step",maxStep},{"mean_block_ms",totalMs/blocks},{"max_block_ms",maxMs},{"allocations",allocations}});
        std::cout<<"Type "<<id<<" energy="<<energy<<" peak="<<peak<<" mean_ms="<<totalMs/blocks<<" max_ms="<<maxMs<<" allocations="<<allocations<<"\n"<<std::flush;
    }
    std::ofstream f(out/"report.json");f<<report.dump(2)<<"\n";
} catch(const std::exception &e) {watch=false;std::cerr<<e.what()<<"\n";return 1;}
