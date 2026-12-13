#include "ModelGrid.h"
#include <NAM/slimmable.h>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numbers>
#include <stdexcept>
#include <cstdlib>
#include <new>

static thread_local bool watchAllocations=false;
static thread_local size_t audioAllocations=0;
void* operator new(size_t n) { if(watchAllocations) ++audioAllocations; if(auto* p=std::malloc(n?n:1)) return p; throw std::bad_alloc(); }
void* operator new[](size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p,size_t) noexcept { std::free(p); }
void operator delete[](void* p,size_t) noexcept { std::free(p); }

using Timer=std::chrono::steady_clock;
static void require(bool ok,const char* text) { if(!ok) throw std::runtime_error(text); }
static void mathTests() {
    for(int mode=0;mode<2;++mode) for(int g=0;g<=99;++g) for(int t=0;t<=99;++t) {
        const auto c=pedal::locate(static_cast<float>(g),static_cast<float>(t),mode);
        float sum=0, x=0, y=0;
        const int gains[]{0,15,30,40,50,60,70,85,90,99}, tones[]{0,15,30,40,50,60,70,85,99};
        for(auto corner:c.corners) {
            require(corner.index>=mode*90 && corner.index<(mode+1)*90,"Wrong mode / index");
            require(corner.weight>=0 && corner.weight<=1,"Invalid weight");
            sum+=corner.weight; x+=gains[(corner.index%90)/9]*corner.weight; y+=tones[corner.index%9]*corner.weight;
        }
        require(std::abs(sum-1)<1.e-5f && std::abs(x-g)<2.e-5f && std::abs(y-t)<2.e-5f,"Nonuniform grid interpolation failed");
    }
    std::cout<<"PASS: all 20,000 integer Gain/Tone/mode positions; weights and nonuniform coordinate reconstruction\n";
}
int main(int argc,char** argv) try {
    mathTests();
    if(argc<2 || std::string(argv[1])=="--math") return 0;
    const std::filesystem::path folder=argv[1];
    const bool lite=argc>2 && std::string(argv[2])=="--lite";
    const auto captures=pedal::scan(folder);
    auto start=Timer::now(); pedal::ModelGrid grid; grid.load(folder,lite);
    std::cout<<"Loaded "<<grid.loaded()<<" captures; quality="<<(lite?"Lite":"Full")<<"; history="<<grid.warmupSamples()
        <<"; seconds="<<std::chrono::duration<double>(Timer::now()-start).count()<<std::endl;
    std::array<float,pedal::quantum> in{},out{},reference{};
    auto direct=nam::get_dsp(captures[40].path,nam::DspLoadOptions{false}); // Standard 50 / 50
    direct->SetPrewarmOnReset(false);
    if(auto* slim=dynamic_cast<nam::SlimmableModel*>(direct.get())) slim->SetSlimmableSize(lite?0.0:1.0);
    direct->Reset(48000,pedal::quantum);
    float* ip=in.data(); float* rp=reference.data();
    for(int n=0;n<direct->GetPrewarmSamples();n+=pedal::quantum) direct->process(&ip,&rp,std::min(pedal::quantum,direct->GetPrewarmSamples()-n));
    auto historyReference=nam::get_dsp(captures[179].path,nam::DspLoadOptions{false});
    historyReference->SetPrewarmOnReset(false);
    if(auto* slim=dynamic_cast<nam::SlimmableModel*>(historyReference.get())) slim->SetSlimmableSize(lite?0.0:1.0);
    historyReference->Reset(48000,pedal::quantum);
    for(int n=0;n<historyReference->GetPrewarmSamples();n+=pedal::quantum) historyReference->process(&ip,&rp,std::min(pedal::quantum,historyReference->GetPrewarmSamples()-n));
    double maxError=0,historyError=0,energy=0,maxPeak=0,maxJump=0,totalMs=0,maxMs=0; int catchup=0; float previous=0;
    std::ofstream csv(argc>3?argv[3]:"probe.csv");
    csv<<"block,gain,tone,mode,elapsed_ms,catching_up,active_models,peak\n";
    constexpr int blocks=2625;
    for(int b=0;b<blocks;++b) {
        for(int s=0;s<pedal::quantum;++s) {
            const double time=(b*pedal::quantum+s)/48000.;
            in[s]=static_cast<float>(0.06*(std::sin(2*std::numbers::pi*110*time)+0.3*std::sin(2*std::numbers::pi*731*time)));
        }
        float gain=50,tone=50; int mode=0;
        if(b>=375) { gain=static_cast<float>((b-375)%700)/699.f*99; tone=99.f-gain; }
        if(b>=1500) { mode=1; gain=(b%100<50)?5.f:95.f; tone=(b%73<36)?10.f:90.f; }
        if(b>=2250) { mode=1; gain=99; tone=99; }
        start=Timer::now(); watchAllocations=true;
        grid.process(in.data(),out.data(),pedal::quantum,gain,tone,mode);
        watchAllocations=false;
        const double ms=std::chrono::duration<double,std::milli>(Timer::now()-start).count(); totalMs+=ms; maxMs=std::max(maxMs,ms);
        if(b<375) {
            direct->process(&ip,&rp,pedal::quantum);
            for(int s=0;s<pedal::quantum;++s) maxError=std::max(maxError,static_cast<double>(std::abs(reference[s]-out[s])));
        }
        historyReference->process(&ip,&rp,pedal::quantum);
        if(b>=2450) for(int s=0;s<pedal::quantum;++s) historyError=std::max(historyError,static_cast<double>(std::abs(reference[s]-out[s])));
        if(grid.isCatchingUp()) ++catchup;
        float peak=0;
        for(float sample:out) { require(std::isfinite(sample),"Nonfinite audio"); energy+=sample*sample; peak=std::max(peak,std::abs(sample)); maxJump=std::max(maxJump,static_cast<double>(std::abs(sample-previous))); previous=sample; }
        maxPeak=std::max(maxPeak,static_cast<double>(peak));
        csv<<b<<','<<gain<<','<<tone<<','<<mode<<','<<ms<<','<<grid.isCatchingUp()<<','<<grid.activeModels()<<','<<peak<<'\n';
    }
    require(maxError<1.e-5,"Grid endpoint differs from official NAM output");
    require(historyError<1.e-5,"History catch-up differs from continuously running reference");
    require(energy>1.e-8,"Output is silent");
    require(audioAllocations==0,"C++ allocation during engine audio processing");
    std::cout<<"PASS: official-core endpoint max_error="<<maxError<<"; sweep finite and non-silent\n"
        <<"mean_block_ms="<<totalMs/blocks<<" max_block_ms="<<maxMs<<" deadline_ms="<<pedal::quantum/48.
        <<" catchup_blocks="<<catchup<<" peak="<<maxPeak<<" max_sample_delta="<<maxJump
        <<" history_error="<<historyError<<" tracked_cpp_allocations="<<audioAllocations<<std::endl;
    return 0;
} catch(const std::exception& e) { std::cerr<<"FAIL: "<<e.what()<<std::endl; return 1; }
