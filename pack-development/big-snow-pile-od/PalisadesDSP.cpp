#include "../../Source/PedalNativeAbi.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <new>
#include <numeric>

namespace {
#include "DeviceTables.inc"
constexpr double pi = 3.141592653589793;
constexpr int oversample = 4, taps = 65, latency = 8;
constexpr const double* curves[]{voice0,voice1,voice2,voice3,voice4,voice5};
constexpr const char* roles[]{"param1","param2","param3","param4","param5","param6","sw1","sw2","param7","param8","param9"};
constexpr double defaults[]{.5,.35,.5,.58,.4,.5,0,0,.5,0,0};
double clean(double x) { return std::isfinite(x) ? std::clamp(x,-32.,32.) : 0.; }
double parallel(double a,double b) { return a*b/(a+b); }
double lookup(const double* table,double x) {
    double idx=std::clamp((x+4)*500,0.,3999.999999);
    int i=static_cast<int>(idx);
    return table[i]+(idx-i)*(table[i+1]-table[i]);
}
// Invert the monotone piecewise-linear feedback I-V curve including its linear conductance.
double invert(const double* table,double g,double current) {
    if(table==voice0) return current/g;
    int lo=0, hi=4000;
    while(hi-lo>1) {
        int mid=(lo+hi)/2;
        if(table[mid]+g*(mid*.002-4)<current) lo=mid;
        else hi=mid;
    }
    double v=lo*.002-4;
    return v+(current-table[lo]-g*v)/(g+500*(table[hi]-table[lo]));
}
struct HighPass {
    double dc=0;
    double tick(double x,double alpha) {
        dc+=alpha*(x-dc);
        return x-dc;
    }
};
struct Coeff {
    const double* diode;
    double bandG,bandStep,feedbackG,capG,openGain,driveDC,inputGain,rfAlpha,inputHP,bufferHP;
    double feedG,loadG,volumeZ,baseFactor,odHP,boostDiv,boostHP,dt;
    double wp,wy,wh,pm,py,ph,preG,wG,wStep,minusW,toneDen;
    bool boost,buffer;
    Coeff(const std::array<double,11>& c,double fs) {
        dt=1/fs;
        double rf=c[6]>=.5 ? 10000+1e6*c[1] : 22000+5e5*std::pow(c[0],3.321928094887362);
        diode=curves[static_cast<int>(c[4]*5+.5)];
        constexpr double bands[]{33e-9,68e-9,220e-9,1e-6,10e-6};
        bandStep=1/(2*fs*bands[static_cast<int>(c[5]*4+.5)]);
        bandG=1/(1000+bandStep);
        constexpr double junctionPf[]{0,4,8,5,0,46};
        capG=2*fs*(47+junctionPf[static_cast<int>(c[4]*5+.5)])*1e-12;
        feedbackG=1/rf+capG;
        openGain=2*pi*15e6/fs;
        driveDC=invert(diode,1/rf,.5e-6);
        boost=c[7]>=.5; buffer=c[10]>=.5;
        double zin=parallel(560e3,6e6);
        double load=parallel(1e6,buffer ? zin : parallel(zin,22000));
        inputGain=load/(10000+load);
        if(buffer) inputGain*=.985;
        rfAlpha=1-std::exp(-dt/(parallel(10000,load)*100e-12));
        inputHP=1-std::exp(-dt/((22000+(buffer?85:parallel(10000,zin)))*1e-6));
        bufferHP=1-std::exp(-dt/(100e-9*(zin+11000)));
        double left=std::max(.01,5000*(1-c[2])), right=std::max(.01,5000*c[2]);
        double gl=1/left, gr=1/(right+1000);
        preG=2*fs*(c[9]>=.5 ? 68e-9 : 150e-9);
        wStep=dt/(2*330e-9); wG=1/(330+wStep);
        double sum=gl+gr+wG;
        wp=gl/sum; wy=gr/sum; wh=wG/sum;
        pm=1/(preG+.0011+wp*(gr+wG));
        py=pm*wp*gr; ph=pm*wp*wG;
        minusW=1000*gr;
        toneDen=1+openGain*(minusW*(wp*py+wy)+(1-minusW)-py);
        double upper=1000+1e5*(1-c[3]), lower=1e5*c[3];
        double baseLoad=parallel(560e3,6e6);
        feedG=1/(upper+dt/(2e-6)); loadG=1/(baseLoad+dt/(2e-7));
        volumeZ=1/(feedG+loadG+1/std::max(lower,.01)); baseFactor=baseLoad*loadG;
        odHP=1-std::exp(-dt/((boost?300000.:500000.)*10e-6));
        double bottom=parallel(4700+1e5*c[8],1e6),top=1e5*(1-c[8]);
        boostDiv=bottom/(bottom+top);
        boostHP=1-std::exp(-dt/((bottom+top+9000)*1e-6));
    }
};
struct Channel {
    double feedCharge=0,baseCharge=0,previous=0,ref=0,tp=0,rf=0,bandHistory=0,capHistory=0,op=0,dc=0,preState=0,wState=0,tonePole=0,charge=0;
    HighPass inHP,bufHP,outHP,boostHP;
    std::array<double,taps> ring{};
    std::array<float,latency> dry{};
    int head=0,dryHead=0;
    bool initialized=false;
    void bias(const Coeff& q) {
        if(!initialized) { capHistory=op=q.driveDC; initialized=true; }
        dc=q.driveDC;
    }
    double tick(double x,const Coeff& q) {
        rf+=q.rfAlpha*(x-rf);
        double p=inHP.tick(q.inputGain*((q.buffer ? bufHP.tick(rf,q.bufferHP) : rf)-ref),q.inputHP);
        double weight=1/(1+q.openGain);
        double freeMinus=p+(op-p)*weight;
        double ic=q.capG*capHistory+.5e-6;
        double d=invert(q.diode,q.feedbackG+q.bandG*weight,q.bandG*(freeMinus-bandHistory)+ic);
        double m=freeMinus-weight*d;
        double y=m+d;
        if(y>2.741 || y< -2.839) {
            y=std::clamp(y,-2.839,2.741);
            d=invert(q.diode,q.feedbackG+q.bandG,q.bandG*(y-bandHistory)+ic);
            m=y-d;
        }
        op=y; capHistory=2*d-capHistory;
        double bandI=q.bandG*(m-bandHistory);
        bandHistory+=2*q.bandStep*bandI;
        double u=y-dc;
        // Eliminate both tone-pot ends, then solve the bounded second op-amp.
        double p0=q.pm*(.001*(u+ref)+.0001*ref+q.preG*preState)+q.ph*wState;
        double w0=q.wp*p0+q.wh*wState;
        double toneBias=(dc-.011)/1.1;
        double tone=std::clamp((tonePole+q.openGain*(p0-q.minusW*w0))/q.toneDen,
                               ref-2.85-toneBias,ref+2.73-toneBias);
        tp=p0+q.py*tone;
        double w=w0+(q.wp*q.py+q.wy)*tone;
        preState=2*tp-preState;
        wState+=2*q.wStep*q.wG*(w-wState);
        tonePole=tone;
        tone-=ref;
        ref+=q.dt/47e-6*(bandI+p/22000+(tp-ref)/10000+tone/101000-ref/5000);
        double volNode=q.volumeZ*(q.feedG*(tone-feedCharge)+q.loadG*baseCharge);
        feedCharge+=q.dt*1e6*q.feedG*(tone-feedCharge-volNode);
        double baseDrive=volNode-baseCharge;
        baseCharge+=q.dt*1e7*q.loadG*baseDrive;
        double od=outHP.tick(.993*(ref+q.baseFactor*baseDrive),q.odHP);
        if(!q.boost) return od;
        double base=od-charge;
        charge+=q.dt*1e6*lookup(boostCurrent,base);
        return q.boostDiv*boostHP.tick(lookup(boostVoltage,base),q.boostHP);
    }
};
struct Instance {
    double rate;
    Channel ch[2];
    std::array<double,taps> kernel{};
    explicit Instance(double r):rate(r) {
        for(int i=0;i<taps;i++) {
            double x=i-(taps-1)*.5;
            double sinc=x==0 ? .225 : std::sin(pi*.225*x)/(pi*x);
            kernel[i]=sinc*(.42-.5*std::cos(2*pi*i/(taps-1))+.08*std::cos(4*pi*i/(taps-1)));
        }
        double sum=std::accumulate(kernel.begin(),kernel.end(),0.);
        for(double& k:kernel) k/=sum;
    }
};
void* create(double rate,uint32_t) {
    if(!std::isfinite(rate)||rate<8000||rate>768000) return nullptr;
    return new(std::nothrow) Instance(rate);
}
void destroy(void* p) { delete static_cast<Instance*>(p); }
void process(void* p,const float* const* inputs,float* const* outputs,uint32_t frames,const float* controls,uint32_t enabled) {
    if(!p || !outputs) return;
    auto& inst=*static_cast<Instance*>(p);
    std::array<double,11> c{};
    for(size_t i=0;i<c.size();i++)
        c[i]=controls && std::isfinite(controls[i]) ? std::clamp<double>(controls[i],0,1) : defaults[i];
    Coeff q(c,inst.rate*oversample);
    for(int side=0;side<2;side++) {
        if(!outputs[side]) continue;
        auto& s=inst.ch[side]; s.bias(q);
        for(uint32_t n=0;n<frames;n++) {
            float raw=inputs && inputs[side] ? inputs[side][n] : 0.f;
            double x=clean(raw);
            float dry=s.dry[s.dryHead];
            s.dry[s.dryHead]=std::isfinite(raw) ? raw : 0.f; s.dryHead=(s.dryHead+1)%latency;
            for(int j=1;j<=oversample;j++) {
                s.ring[s.head]=s.tick(s.previous+(x-s.previous)*j/oversample,q);
                s.head=(s.head+1)%taps;
            }
            s.previous=x;
            double wet=0;
            for(int i=0;i<taps;i++) wet+=inst.kernel[i]*s.ring[(s.head+i)%taps];
            outputs[side][n]=enabled ? static_cast<float>(clean(wet)) : dry;
        }
    }
}
const PedalNativeApiV1 api{1,11,roles,0,create,destroy,process};
}
extern "C" __declspec(dllexport) const PedalNativeApiV1* pedal_native_get_api(uint32_t v) { return v==1 ? &api : nullptr; }
extern "C" __declspec(dllexport) uint32_t pedal_native_latency_48k() { return latency; }

