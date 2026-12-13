#include "ExperimentalHallFDN.h"
#include "MorphConvolver.h"
#include <json.hpp>
#include <fstream>
#include <iostream>
#include <chrono>
#include <new>
#include <cstdlib>
#include <cstring>
#include <xmmintrin.h>
using json=nlohmann::json;
using FDN=pedal::experimental::HallFDN;
namespace {thread_local bool watching=false;size_t allocations=0;}
void *operator new(size_t n) {if(watching) ++allocations;if(auto p=std::malloc(n?n:1))return p;throw std::bad_alloc();}
void *operator new[](size_t n) {return ::operator new(n);}
void operator delete(void *p) noexcept {std::free(p);}
void operator delete[](void *p) noexcept {std::free(p);}
void operator delete(void *p,size_t) noexcept {std::free(p);}
void operator delete[](void *p,size_t) noexcept {std::free(p);}
FDN::Parameters parameters(const json &state) {
    FDN::Parameters p;p.t60=state.at("t60").get<FDN::Bands>();p.output=state.at("output").get<FDN::Bands>();
    p.shelfDamping=state.value("shelf_damping",false);
    if(state.contains("eq"))p.eq=state.at("eq").get<decltype(p.eq)>();
    for(const auto &c:p.eq) {
        for(float x:c)if(!std::isfinite(x))throw std::runtime_error("Invalid EQ coefficient");
        if(!(1+c[3]+c[4]>0 && 1-c[3]+c[4]>0 && 1-c[4]>0))throw std::runtime_error("Unstable EQ section");
    }
    return p;
}
std::vector<float> read(const std::filesystem::path &p) {
    std::ifstream f(p,std::ios::binary|std::ios::ate);const auto n=f.tellg();
    if(n<=0 || n%4 || n>48000LL*120*16)throw std::runtime_error("Invalid audio size");
    std::vector<float>x(size_t(n)/4);f.seekg(0);f.read(reinterpret_cast<char*>(x.data()),n);
    if(!f || std::any_of(x.begin(),x.end(),[](float v){return !std::isfinite(v);}))throw std::runtime_error("Invalid audio");return x;
}
std::vector<float> readMatrix(const std::filesystem::path &p) {
    if(p.extension()!=".wav") return read(p);
    std::ifstream f(p,std::ios::binary);
    char riff[12]{};f.read(riff,12);
    if(!f || std::memcmp(riff,"RIFF",4) || std::memcmp(riff+8,"WAVE",4)) throw std::runtime_error("Invalid matrix WAV");
    uint16_t format=0,channels=0,bits=0;uint32_t rate=0;std::vector<float> audio;bool gotFmt=false,gotData=false;
    while(f && !gotData) {
        char id[4]{};uint32_t size=0;f.read(id,4);f.read(reinterpret_cast<char*>(&size),4);if(!f)break;
        if(!std::memcmp(id,"fmt ",4)) {
            std::vector<unsigned char> chunk(size);f.read(reinterpret_cast<char*>(chunk.data()),size);if(!f || size<16)throw std::runtime_error("Invalid matrix WAV format");
            std::memcpy(&format,chunk.data(),2);std::memcpy(&channels,chunk.data()+2,2);std::memcpy(&rate,chunk.data()+4,4);std::memcpy(&bits,chunk.data()+14,2);
            if(format==0xfffe && size>=40)std::memcpy(&format,chunk.data()+24,2);gotFmt=true;
        } else if(!std::memcmp(id,"data",4)) {
            if(size%4 || size>48000ULL*120*16)throw std::runtime_error("Invalid matrix WAV data size");
            audio.resize(size/4);f.read(reinterpret_cast<char*>(audio.data()),size);gotData=bool(f);
        } else f.seekg(size,std::ios::cur);
        if(size&1)f.seekg(1,std::ios::cur);
    }
    if(!gotFmt || !gotData || format!=3 || channels!=4 || rate!=48000 || bits!=32 || audio.empty() ||
       std::any_of(audio.begin(),audio.end(),[](float v){return !std::isfinite(v);}))throw std::runtime_error("Expected finite 48 kHz four-channel float32 matrix WAV");
    return audio;
}
int main(int argc,char **argv) try {
    _mm_setcsr(_mm_getcsr()|0x8040u);
    if(argc!=6)throw std::runtime_error("HallPrototype impulse|render <model.json> <index|jobs.json> <seconds|input.f32> <new-output>");
    const auto configPath=std::filesystem::u8path(argv[2]),output=std::filesystem::u8path(argv[5]);
    if(std::filesystem::exists(output))throw std::runtime_error("Output already exists");
    json cfg;{std::ifstream f(configPath);f>>cfg;}
    if(std::string(argv[1])=="impulse") {
        const auto p=parameters(cfg.at("states").at(std::stoi(argv[3])));
        const int count=int(std::stod(argv[4])*48000);
        if(count<1 || count>48000*120)throw std::runtime_error("Invalid duration");
        std::vector<float> audio(size_t(count)*4);
        for(int input=0;input<2;++input) {
            FDN fdn;fdn.set(p,true);
            for(int n=0;n<count;++n){auto y=fdn.tick(n==0&&input==0?1.f:0.f,n==0&&input==1?1.f:0.f);audio[size_t(n)*4+input*2]=y[0];audio[size_t(n)*4+input*2+1]=y[1];}
        }
        std::ofstream f(output,std::ios::binary);f.write(reinterpret_cast<const char*>(audio.data()),audio.size()*4);if(!f)throw std::runtime_error("Write failed");return 0;
    }
    if(std::string(argv[1])!="render")throw std::runtime_error("Unknown command");
    const auto supplied=read(std::filesystem::u8path(argv[4]));if(supplied.size()%2)throw std::runtime_error("Stereo input required");
    json jobs;{std::ifstream f(std::filesystem::u8path(argv[3]));f>>jobs;}
    const int early=cfg.at("early_samples");
    pedal::MorphConvolver::Bank bank(early);
    for(const auto &state:cfg.at("states")) {
        const auto file=state.value("ir_file",state.value("early_file",std::string{}));
        if(file.empty())throw std::runtime_error("State has no IR file");
        auto raw=readMatrix(configPath.parent_path()/file);
        if(raw.size()%4 || raw.size()>size_t(early)*4)throw std::runtime_error("IR shape exceeds bank limit");
        const int samples=int(raw.size()/4);pedal::MorphConvolver::Impulse ir;for(int c=0;c<4;++c){ir[c].resize(samples);for(int n=0;n<samples;++n)ir[c][n]=raw[size_t(n)*4+c];}bank.add(ir);
    }
    const auto da=cfg.at("decay_axis").get<std::vector<float>>(),ta=cfg.at("tone_axis").get<std::vector<float>>();
    auto interval=[](const std::vector<float>&axis,float x){int lo=0;while(lo+2<int(axis.size())&&x>axis[lo+1])++lo;return std::pair{lo,std::clamp((x-axis[lo])/(axis[lo+1]-axis[lo]),0.f,1.f)};};
    std::filesystem::create_directories(output);json report;
    for(const auto &job:jobs.at("jobs")) {
        const std::string id=job.at("id");if(id.empty()||id.find_first_of("/\\:.")!=std::string::npos)throw std::runtime_error("Unsafe job id");
        pedal::MorphConvolver conv(bank);FDN fdn;std::vector<float> result(supplied.size());
        const bool fdnEnabled=job.value("fdn_enabled",true);const int delaySamples=fdnEnabled?job.value("fdn_delay_samples",0):0;
        if(delaySamples<0 || delaySamples>48000*10)throw std::runtime_error("Invalid FDN delay");
        std::vector<float> delayL(static_cast<size_t>(delaySamples),0.f),delayR(static_cast<size_t>(delaySamples),0.f);size_t delayCursor=0;
        std::array<float,128> il{},ir{},fl{},fr{},ol{},orr{};double sum=0,maximum=0,energy=0;int blocks=0;allocations=0;
        for(int pos=0;pos<int(supplied.size()/2);pos+=128) {
            const int n=std::min(128,int(supplied.size()/2)-pos);
            float d=job.at("decay"),t=job.at("tone");
            if(job.value("sweep",false)){d=float(.5-.5*std::cos(pos/48000.*1.1));t=float(.5-.5*std::cos(pos/48000.*1.7));}
            auto [di,df]=interval(da,d);auto [ti,tf]=interval(ta,t);pedal::MorphConvolver::Selection selection;FDN::Parameters p;p.t60.fill(0);p.output.fill(0);
            for(auto &section:p.eq)section.fill(0);
            for(int a=0;a<2;++a)for(int b=0;b<2;++b){const int idx=(di+a)*3+ti+b;const float w=(a?df:1-df)*(b?tf:1-tf);selection.add(idx,w);auto q=parameters(cfg.at("states")[idx]);p.shelfDamping=q.shelfDamping;for(int k=0;k<4;++k){p.t60[k]+=w*q.t60[k];p.output[k]+=w*q.output[k];}for(int s=0;s<FDN::eqSections;++s)for(int k=0;k<5;++k)p.eq[s][k]+=w*q.eq[s][k];}
            for(int i=0;i<n;++i){il[i]=supplied[size_t(pos+i)*2];ir[i]=supplied[size_t(pos+i)*2+1];}
            const auto start=std::chrono::steady_clock::now();watching=true;
            conv.setSelection(selection,pos==0);if(fdnEnabled)fdn.set(p,pos==0);conv.process(il.data(),ir.data(),ol.data(),orr.data(),n);
            if(fdnEnabled)for(int i=0;i<n;++i){
                if(delaySamples){fl[i]=delayL[delayCursor];fr[i]=delayR[delayCursor];delayL[delayCursor]=il[i];delayR[delayCursor]=ir[i];if(++delayCursor==size_t(delaySamples))delayCursor=0;}
                else {fl[i]=il[i];fr[i]=ir[i];}
                auto y=fdn.tick(fl[i],fr[i]);ol[i]+=y[0];orr[i]+=y[1];
            }
            watching=false;const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();sum+=ms;maximum=std::max(maximum,ms);++blocks;
            for(int i=0;i<n;++i){if(!std::isfinite(ol[i])||!std::isfinite(orr[i]))throw std::runtime_error("Nonfinite output");result[size_t(pos+i)*2]=ol[i];result[size_t(pos+i)*2+1]=orr[i];energy+=double(ol[i])*ol[i]+double(orr[i])*orr[i];}
        }
        if(allocations || energy<1e-12)throw std::runtime_error("Callback allocation or silence");
        std::ofstream f(output/(id+".f32"),std::ios::binary);f.write(reinterpret_cast<const char*>(result.data()),result.size()*4);
        report["jobs"].push_back({{"job",job},{"mean_block_ms",sum/blocks},{"max_block_ms",maximum},{"allocations",allocations},{"energy",energy}});
        std::cout<<id<<" mean="<<sum/blocks<<" max="<<maximum<<std::endl;
    }
    std::ofstream f(output/"report.json");f<<report.dump(2);
} catch(const std::exception &e){watching=false;std::cerr<<e.what()<<std::endl;return 1;}
