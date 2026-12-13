#include "MorphConvolver.h"
#include "HybridReverbTail.h"
#include <iostream>
#include <random>

int main() {
    try {
        {
            using Tail=pedal::HybridReverbTail;
            Tail::Parameters p;
            p.t60={.05f,.05f};
            p.gain={1,1};
            p.echoSamples=96;
            Tail tail({true,1,{0,300}});
            tail.set(p);
            tail.setOnset(0,1,.75f);
            for(int i=0;i<=396;++i) {
                const auto out=tail.tick(i==0?1.f:0.f,0.f);
                if((i==96 && out[0]!=.25f) || (i==396 && out[0]!=.75f))
                    throw std::runtime_error("Adaptive tail did not mix the two fixed-time entrances");
            }
            Tail moving({true,1,{0,300}});
            moving.set(p);
            moving.setOnset(0,0,0);
            for(int i=0;i<=396;++i) {
                if(i==50) moving.setOnset(1,1,0);
                const auto out=moving.tick(i==0?1.f:0.f,0.f);
                if(i==396 && !(out[0]>.15f && out[0]<.17f))
                    throw std::runtime_error("Adaptive tail lost shared input history while changing onset");
            }
            std::cout<<"Adaptive tail blends fixed taps and retains input history\n";
        }
        using C=pedal::MorphConvolver;
        constexpr int length=41091, count=90031;
        std::mt19937 random(6251);
        std::uniform_real_distribution<float> distribution(-.01f,.01f);
        C::Impulse ir;
        for (auto &channel:ir) { channel.resize(length); for(auto &v:channel) v=distribution(random); }
        C::Bank bank(length); bank.add(ir);
        C convolver(bank);
        C::Selection selection; selection.add(0,1); convolver.setSelection(selection);
        std::vector<float> l(count),r(count),ol(count),orr(count);
        l[0]=.7f; l[1333]=.3f; r[11]=-.4f; r[491]=.9f;
        for (int pos=0;pos<count;) {
            const int n=std::min(count-pos,1+int(random()%513));
            convolver.process(l.data()+pos,r.data()+pos,ol.data()+pos,orr.data()+pos,n); pos+=n;
        }
        float error=0;
        for (int i=0;i<count;++i) for (int c=0;c<2;++c) {
            auto tap=[&](int offset,int channel,float scale) { return i>=offset && i-offset<length ? ir[channel][i-offset]*scale : 0.f; };
            const float expected=tap(0,c,.7f)+tap(1333,c,.3f)+tap(11,2+c,-.4f)+tap(491,2+c,.9f);
            error=std::max(error,std::abs((c?orr[i]:ol[i])-expected));
        }
        if (error>2e-6f) throw std::runtime_error("Nonuniform stereo convolution differs from direct FIR");
        std::cout<<"Stereo 2x2 FIR parity, all partition boundaries and variable blocks: max error="<<error<<"\n";
        // A selection update must retain the entire already-fed impulse history.
        C::Impulse same=ir; bank.add(same);
        C morph(bank); C::Selection one; one.add(0,1); morph.setSelection(one);
        std::fill(ol.begin(),ol.end(),0.f); std::fill(orr.begin(),orr.end(),0.f);
        for(int i=0;i<count;++i) {
            if(i==1000) { C::Selection other; other.add(1,1); morph.setSelection(other); }
            morph.process(l.data()+i,r.data()+i,ol.data()+i,orr.data()+i,1);
        }
        float morphError=0;
        for(int i=0;i<count;++i) {
            const float expected=(i<length?ir[0][i]*.7f:0.f)+(i>=1333&&i-1333<length?ir[0][i-1333]*.3f:0.f)+
                (i>=11&&i-11<length?ir[2][i-11]*-.4f:0.f)+(i>=491&&i-491<length?ir[2][i-491]*.9f:0.f);
            morphError=std::max(morphError,std::abs(ol[i]-expected));
        }
        if(morphError>2e-6f) throw std::runtime_error("Morphing lost history or gain");
        std::cout<<"Live morph retains full tail: max error="<<morphError<<"\n";
        // Exact input-column deduplication must retain stereo output and the
        // same gain as the full matrix, including mixed deduplicated/full grids.
        ir[2]=ir[0]; ir[3]=ir[1];
        C::Bank dedupBank(length); dedupBank.add(ir); dedupBank.add(same);
        C dedup(dedupBank); C::Selection blend; blend.add(0,.6f); blend.add(1,.4f);
        dedup.setSelection(blend);
        for(int pos=0;pos<count;) {
            const int n=std::min(count-pos,1+int(random()%513));
            dedup.process(l.data()+pos,r.data()+pos,ol.data()+pos,orr.data()+pos,n); pos+=n;
        }
        float dedupError=0;
        for(int i=0;i<count;++i) for(int c=0;c<2;++c) {
            auto sample=[&](const C::Impulse &h,int offset,int channel,float scale) {
                return i>=offset && i-offset<length?h[channel][i-offset]*scale:0.f;
            };
            auto expected=[&](const C::Impulse &h) {
                return sample(h,0,c,.7f)+sample(h,1333,c,.3f)+sample(h,11,2+c,-.4f)+sample(h,491,2+c,.9f);
            };
            dedupError=std::max(dedupError,std::abs((c?orr[i]:ol[i])-(.6f*expected(ir)+.4f*expected(same))));
        }
        if(dedupError>2e-6f) throw std::runtime_error("Deduplicated/mixed stereo matrix differs from direct FIR");
        std::cout<<"Deduplicated and full stereo matrix blend: max error="<<dedupError<<"\n";
        {
            constexpr int longLength=200123,longCount=450911;
            C::Bank longBank(longLength);
            std::vector<C::Impulse> impulses(8);
            C::Selection corners;
            for(int k=0;k<8;++k) {
                auto &h=impulses[k];
                for(auto &channel:h) {channel.resize(longLength);for(auto &v:channel) v=distribution(random);}
                if(k%2==0) {h[2]=h[0];h[3]=h[1];}
                longBank.add(h);corners.add(k,.125f);
            }
            C longConvolution(longBank);longConvolution.setSelection(corners);
            std::vector<float> a(longCount),b(longCount),left(longCount),right(longCount);
            a[0]=.7f;a[120003]=-.3f;b[110]=.4f;b[200031]=.2f;
            for(int pos=0;pos<longCount;) {
                const int n=std::min(longCount-pos,1+int(random()%513));
                longConvolution.process(a.data()+pos,b.data()+pos,left.data()+pos,right.data()+pos,n);pos+=n;
            }
            float longError=0;
            for(int i=0;i<longCount;++i) for(int c=0;c<2;++c) {
                float expected=0;
                for(const auto &h:impulses) {
                    auto tap=[&](int offset,int channel,float scale) {return i>=offset && i-offset<longLength?h[channel][i-offset]*scale:0.f;};
                    expected+=(tap(0,c,.7f)+tap(120003,c,-.3f)+tap(110,2+c,.4f)+tap(200031,2+c,.2f))*.125f;
                }
                longError=std::max(longError,std::abs((c?right[i]:left[i])-expected));
            }
            if(longError>2e-6f) throw std::runtime_error("Scheduled long tier missed a deadline or partition history wrap");
            std::cout<<"Eight-corner long matrix, mixed column storage, scheduled FFT and history wrap: max error="<<longError<<"\n";
        }
        {
            // A late isolated tap exposes parameter steps that are hidden by
            // dense random reverb tails. Constant input must change smoothly
            // even when the largest partition samples a new grid selection.
            constexpr int n=280000, tap=65001;
            C::Impulse a,b;
            for(auto &h:a) h.resize(tap+1);
            for(auto &h:b) h.resize(tap+1);
            a[0][tap]=a[3][tap]=1;b[0][tap]=b[3][tap]=.5f;
            C::Bank source(tap+1);source.add(a);source.add(b);C moving(source);
            C::Selection first,last;first.add(0,1);last.add(1,1);moving.setSelection(first);
            float x=1,l=0,r=0,previous=0,step=0;
            for(int i=0;i<n;++i) {
                if(i==150000) moving.setSelection(last);
                moving.process(&x,&x,&l,&r,1);
                if(i>150000) step=std::max(step,std::abs(l-previous));
                previous=l;
            }
            std::cout<<"Long-tail live control maximum sample step="<<step<<" settled gain="<<l<<"\n";
            // Existing float one-pole weights settle within 5e-5 of unity.
            if(step>.005f || std::abs(l-.5f)>5e-5f) throw std::runtime_error("Long partition produces a stepped knob transition");
        }
    } catch(const std::exception &e) { std::cerr<<e.what()<<"\n"; return 1; }
}
