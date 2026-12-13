#pragma once
#include <array>
#include <algorithm>
#include <cmath>
#include <vector>

namespace pedal::experimental {
// Authoring prototype only. 48 kHz, static delay topology, four damping bands.
// Orthogonal feedback plus band gains strictly below one gives a passive loop.
class HallFDN {
public:
    static constexpr int lines=16;
    static constexpr std::array<int,lines> lengths{1493,1601,1747,1867,1999,2137,2281,2437,2593,2767,2953,3137,3343,3559,3793,4027};
    using Bands=std::array<float,4>;
    using Biquad=std::array<float,5>; // b0,b1,b2,a1,a2, normalized a0=1
    static constexpr int eqSections=8;
    struct Parameters {
        Bands t60{2,2,2,2}, output{1,1,1,1};
        bool shelfDamping=false;
        std::array<Biquad,eqSections> eq=[] {std::array<Biquad,eqSections> v{};for(auto &b:v)b[0]=1;return v;}();
    };
    HallFDN() {for(int i=0;i<lines;++i) buffers[i].resize(lengths[i]);}
    void set(const Parameters &p,bool immediate=false) noexcept {
        shelfDamping=p.shelfDamping;
        for(int i=0;i<lines;++i) for(int b=0;b<4;++b)
            target[i][b]=std::pow(10.f,-3.f*lengths[i]/(48000.f*std::clamp(p.t60[b],.06f,300.f)));
        if(shelfDamping)for(int i=0;i<lines;++i) {
            // Serial shelves avoid leakage of the shortest T60 into every band.
            // Conservative product bound keeps the static feedback transfer <=1.
            constexpr std::array<float,3> k{.01636392f,.06554346f,.33945426f};
            float bound=target[i][0];
            for(int s=0;s<3;++s)bound*=std::max(1.f,target[i][s+1]/target[i][s]);
            shelfTarget[i][0][0]=target[i][0]/std::max(1.f,bound/0.999999f);
            for(int s=0;s<3;++s) {
                const float ratio=target[i][s+1]/target[i][s];
                shelfTarget[i][s+1][0]=(ratio+k[s])/(1+k[s]);
                shelfTarget[i][s+1][1]=(-ratio+k[s])/(1+k[s]);
                shelfTarget[i][s+1][2]=(-1+k[s])/(1+k[s]);
            }
        }
        for(int b=0;b<4;++b) outputTarget[b]=std::clamp(p.output[b],0.f,64.f);
        eqTarget=p.eq;
        if(immediate || !initialized) {gain=target;shelfGain=shelfTarget;outputGain=outputTarget;eqGain=eqTarget;initialized=true;}
    }
    std::array<float,2> tick(float left,float right) noexcept {
        std::array<float,lines> v{};
        float yl=0,yr=0;
        for(int i=0;i<lines;++i) {
            const float x=buffers[i][cursor[i]];
            yl+=sign(i,2)*x*.25f;yr+=sign(i,4)*x*.25f;
            if(shelfDamping) {
                for(int s=0;s<4;++s)shelfGain[i][s][0]+=(shelfTarget[i][s][0]-shelfGain[i][s][0])/1440.f;
                float damped=x*shelfGain[i][0][0];
                for(int s=0;s<3;++s) {
                    const auto &c=shelfGain[i][s+1];
                    const float y=c[0]*damped+shelfState[i][s];
                    shelfState[i][s]=(1+c[2]-c[0])*damped-c[2]*y;damped=y;
                }
                v[i]=damped;
            } else {
                const auto split=filter(x,loopState[i]);
                for(int b=0;b<4;++b) {gain[i][b]+=(target[i][b]-gain[i][b])/1440.f;v[i]+=gain[i][b]*split[b];}
            }
        }
        // Normalized Walsh-Hadamard feedback matrix, O(N log N).
        for(int step=1;step<lines;step*=2) for(int base=0;base<lines;base+=step*2) for(int j=0;j<step;++j) {
            const float a=v[base+j],b=v[base+j+step];v[base+j]=a+b;v[base+j+step]=a-b;
        }
        for(int i=0;i<lines;++i) {
            buffers[i][cursor[i]]=v[i]*.25f+(left+sign(i,1)*right)*.25f;
            if(++cursor[i]==lengths[i]) cursor[i]=0;
        }
        const auto a=filter(yl,outputState[0]),b=filter(yr,outputState[1]);
        yl=yr=0;
        for(int band=0;band<4;++band) {
            outputGain[band]+=(outputTarget[band]-outputGain[band])/1440.f;
            yl+=a[band]*outputGain[band];yr+=b[band]*outputGain[band];
        }
        // Output-only calibration leaves the passive feedback network unchanged.
        for(int section=0;section<eqSections;++section) {
            auto &c=eqGain[section];
            for(int k=0;k<5;++k)c[k]+=(eqTarget[section][k]-c[k])/1440.f;
            auto process=[&](float x,int channel) {
                auto &z=eqState[channel][section];
                const float y=c[0]*x+z[0];
                z[0]=c[1]*x-c[3]*y+z[1];z[1]=c[2]*x-c[4]*y;return y;
            };
            yl=process(yl,0);yr=process(yr,1);
        }
        return {yl,yr};
    }
private:
    static float sign(int index,int row) noexcept {int n=index&row; n^=n>>2;n^=n>>1;return n&1?-1.f:1.f;}
    static Bands filter(float x,std::array<float,3> &state) noexcept {
        // Parallel first-order lowpasses form a telescoping complementary split.
        constexpr std::array<float,3> alpha{.03219469f,.12269423f,.40761515f};
        for(int i=0;i<3;++i) state[i]+=alpha[i]*(x-state[i]);
        return {state[0],state[1]-state[0],state[2]-state[1],x-state[2]};
    }
    std::array<std::vector<float>,lines> buffers;
    std::array<int,lines> cursor{};
    std::array<std::array<float,3>,lines> loopState{};
    std::array<std::array<float,3>,2> outputState{};
    std::array<std::array<std::array<float,3>,4>,lines> shelfGain{},shelfTarget{};
    std::array<std::array<float,3>,lines> shelfState{};
    std::array<Bands,lines> gain{},target{};
    Bands outputGain{},outputTarget{};
    std::array<Biquad,eqSections> eqGain{},eqTarget{};
    std::array<std::array<std::array<float,2>,eqSections>,2> eqState{};
    bool initialized=false;
    bool shelfDamping=false;
};
}
