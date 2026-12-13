#pragma once
#include <array>
#include <vector>

// Offline authoring only. No third-party plug-in is used by the pedal runtime.
namespace bigsky {
struct Mapping { const char *name; int decay, secondary, tone, mod; bool feedback; };
constexpr std::array<Mapping, 12> mapping{{
    {"BLOOM",4,5,6,7,false}, {"CLOUD",13,14,15,16,false},
    {"CHORALE",21,22,23,24,false}, {"SHIMMER",29,30,31,32,false},
    {"MAGNETO",40,41,42,43,true}, {"NONLINEAR",50,51,52,53,true},
    {"REFLECTIONS",62,63,64,65,false}, {"ROOM",72,73,74,75,false},
    {"HALL",81,82,83,84,false}, {"PLATE",90,91,92,93,false},
    {"SPRING",98,99,100,101,false}, {"SWELL",107,108,109,110,false}
}};

// Explicit indices prevent NONLINEAR_Decay (a special parameter) being selected
// instead of the common Time control by a suffix/name search.
void capture(juce::AudioPluginFormat &format, const juce::PluginDescription &description,
             const juce::File &specFile) {
    const auto config = juce::JSON::parse(specFile);
    if (!config.isObject() || !config["jobs"].isArray()) throw std::runtime_error("Invalid capture job file");
    const auto root = specFile.getParentDirectory().getChildFile(config["output"].toString());
    if (!root.createDirectory()) throw std::runtime_error("Cannot create capture directory");
    constexpr int fs = 48000, bs = 512;
    const int maximum = juce::jlimit(6, 180, int(config.getProperty("max_seconds", 90)));
    const double threshold = std::pow(10., double(config.getProperty("tail_db", -70.)) / 10.);
    int jobNumber = 0;
    for (const auto &job : *config["jobs"].getArray()) {
        const int type = int(job["type"]);
        if (type < 0 || type >= 12) throw std::runtime_error("Invalid type");
        const auto &map = mapping[type];
        const auto key = job["id"].toString();
        if (key.isEmpty() || key.containsAnyOf("/\\:.") || key.length() > 100)
            throw std::runtime_error("Invalid capture ID");
        const auto wav = root.getChildFile(key + ".wav"), reportFile = root.getChildFile(key + ".json");
        ++jobNumber;
        if (wav.existsAsFile() && reportFile.existsAsFile()) {
            const auto previous = juce::JSON::parse(reportFile);
            if (juce::JSON::toString(previous["job"], true) != juce::JSON::toString(job, true) ||
                previous["plugin_version"].toString() != description.version)
                throw std::runtime_error("Existing capture differs from requested job");
            std::cout << "Already captured " << key << std::endl;
            continue;
        }
        if (wav.exists() || reportFile.exists()) throw std::runtime_error("Incomplete capture needs inspection: " + key.toStdString());
        const bool conditioned = bool(job.getProperty("conditioned", false));
        const bool periodic=job.getProperty("identification", "impulse").toString()=="periodic_noise";
        const int power=juce::jlimit(20,22,int(job.getProperty("period_power",20)));
        const int period=periodic?((1<<power)-1):0;
        const int captureSamples=periodic?period:fs*maximum;
        const bool sineCondition=job.getProperty("conditioning", "noise").toString()=="sine";
        const float amplitude = float(job.getProperty("amplitude", conditioned ? .0625 : .25));
        if (!(amplitude > 0 && amplitude <= .25f)) throw std::runtime_error("Invalid probe amplitude");
        juce::AudioBuffer<float> output(4, captureSamples); output.clear();
        juce::var report(new juce::DynamicObject()), snapshot(juce::Array<juce::var>{});
        auto put = [&](const char *k, const juce::var &v) { report.getDynamicObject()->setProperty(k, v); };
        put("job", job); put("type_name", map.name); put("plugin_version", description.version);
        put("sample_rate", fs); put("matrix_channels", "LL,RL,LR,RR (input first, output second)");
        put("identification",periodic?"periodic_noise":"impulse");
        put("method", periodic ? "Independent L/R maximal-length binary sequence; two periods warmup, third recorded; output divided by excitation amplitude; factory special parameters unchanged" : conditioned ? "Central difference around identical 4s noise conditioning; factory special parameters unchanged" : "Independent L/R Dirac; full wet; factory special parameters unchanged");
        int recorded = 0, latency = 0;
        bool allTailsQuiet = true;
        for (int inputChannel = 0; inputChannel < 2; ++inputChannel) {
            const int trials = conditioned ? 2 : 1;
            std::array<std::unique_ptr<juce::AudioPluginInstance>, 2> instances;
            for (int trial = 0; trial < trials; ++trial) {
                juce::String error;
                instances[trial] = format.createInstanceFromDescription(description, fs, bs, error);
                if (!instances[trial]) throw std::runtime_error(error.toStdString());
                auto &p = instances[trial]->getParameters();
                if (p.size() != 117 || p[map.decay]->getName(128) != juce::String(map.name) + (type == 4 ? "_DelayTime" : type == 5 ? "_Time" : type == 6 ? "_RoomSize" : "_Decay") ||
                    p[map.tone]->getName(128) != juce::String(map.name) + (type == 6 ? "_Damping" : "_Tone"))
                    throw std::runtime_error("Source parameter contract changed");
                std::vector<float> defaults;
                for (auto *param : p) defaults.push_back(param->getValue());
                p[1]->setValueNotifyingHost(float(type) / 11.f);
                if (p[1]->getCurrentValueAsText().trim() != map.name) throw std::runtime_error("Wrong source type");
                p[0]->setValueNotifyingHost(1); p[2]->setValueNotifyingHost(.5f); p[3]->setValueNotifyingHost(.5f);
                p[116]->setValueNotifyingHost(0);
                const std::array<std::pair<int, const char *>, 4> changes{{
                    {map.decay,"decay"},{map.secondary,"secondary"},{map.tone,"tone"},{map.mod,"mod"}}};
                for (const auto &[index, field] : changes) if (job.hasProperty(field)) {
                    const float value = float(job[field]);
                    if (!std::isfinite(value) || value < 0 || value > 1) throw std::runtime_error("Invalid normalized control");
                    p[index]->setValueNotifyingHost(value);
                }
                for (int index = 4; index < 116; ++index) {
                    const bool common = index == map.decay || index == map.secondary || index == map.tone || index == map.mod;
                    if (!common && p[index]->getValue() != defaults[index]) throw std::runtime_error("Special parameter was changed");
                }
                instances[trial]->setNonRealtime(true); instances[trial]->setRateAndBufferSizeDetails(fs, bs);
                instances[trial]->prepareToPlay(fs, bs);
                latency = instances[trial]->getLatencySamples();
                if (!inputChannel && !trial) {
                    for (auto *param : p) {
                        juce::var v(new juce::DynamicObject());
                        v.getDynamicObject()->setProperty("name", param->getName(128));
                        v.getDynamicObject()->setProperty("value", param->getValue());
                        v.getDynamicObject()->setProperty("text", param->getCurrentValueAsText());
                        snapshot.append(v);
                    }
                }
            }
            std::array<juce::AudioBuffer<float>,2> work{juce::AudioBuffer<float>(2,bs),juce::AudioBuffer<float>(2,bs)};
            juce::MidiBuffer midi;
            uint32_t seed = 0x6ac34e21u;
            uint64_t sequenceCounter=0;
            auto noise = [&] {
                if(periodic) {
                    if(sequenceCounter++%period==0) seed=1;
                    const uint32_t bit=seed&1,mask=power==20?0x90000u:power==21?0x140000u:0x300000u;
                    seed=(seed>>1)^((0u-bit)&mask);
                    return bit?amplitude:-amplitude;
                }
                seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
                return (float(seed >> 8) / 8388608.f - 1.f) * .15f;
            };
            // The same preconditioning is delivered to the +/- instances. Their
            // difference cancels the existing reverb, retaining the incremental IR.
            const int warmup=periodic?period*2:fs*4;
            for (int pos = 0; pos < warmup; pos += bs) {
                const int n = std::min(bs, warmup - pos);
                if(periodic && pos%period==0) seed=0x6ac34e21u;
                work[0].setSize(2,n,false,false,true); work[0].clear();
                if(periodic) for(int i=0;i<n;++i) work[0].setSample(inputChannel,i,noise());
                if (conditioned) for (int i=0;i<n;++i) { const float x=sineCondition?float(.15*std::sin(2.*juce::MathConstants<double>::pi*220.*(pos+i)/fs)):noise(); work[0].setSample(0,i,x); work[0].setSample(1,i,x); }
                if (conditioned) work[1].makeCopyOf(work[0],true);
                for (int trial=0;trial<trials;++trial) instances[trial]->processBlock(work[trial],midi);
            }
            double energy = 0, windowEnergy = 0;
            int quietWindows = 0, windowSamples = 0, end = captureSamples;
            if(periodic) seed=0x6ac34e21u;
            for (int pos=0;pos<captureSamples;pos+=bs) {
                const int n=std::min(bs,captureSamples-pos);
                work[0].setSize(2,n,false,false,true); work[0].clear();
                if(periodic) for(int i=0;i<n;++i) work[0].setSample(inputChannel,i,noise());
                if (conditioned && pos < fs) for (int i=0;i<n;++i) { const float x=sineCondition?float(.15*std::sin(2.*juce::MathConstants<double>::pi*220.*(pos+i)/fs)):noise(); work[0].setSample(0,i,x); work[0].setSample(1,i,x); }
                if (conditioned) work[1].makeCopyOf(work[0],true);
                if (!pos && !periodic) {
                    work[0].addSample(inputChannel,0,amplitude);
                    if (conditioned) work[1].addSample(inputChannel,0,-amplitude);
                }
                for (int trial=0;trial<trials;++trial) instances[trial]->processBlock(work[trial],midi);
                for (int i=0;i<n;++i) {
                    for (int c=0;c<2;++c) {
                        const float value=(work[0].getSample(c,i)-(conditioned?work[1].getSample(c,i):0.f))/(amplitude*float(trials));
                        if (!std::isfinite(value)) throw std::runtime_error("Nonfinite capture");
                        output.setSample(inputChannel*2+c,pos+i,value);
                        windowEnergy+=double(value)*value;
                    }
                    if (++windowSamples==fs) {
                        energy+=windowEnergy;
                        quietWindows=(pos+i>fs*5 && windowEnergy < std::max(1e-24,energy*threshold))?quietWindows+1:0;
                        windowEnergy=0; windowSamples=0;
                    }
                }
                if (!periodic && quietWindows>=2) { end=pos+n; break; }
            }
            allTailsQuiet = allTailsQuiet && quietWindows >= 2;
            recorded=std::max(recorded,end);
            for (int trial=0;trial<trials;++trial) instances[trial]->releaseResources();
        }
        // Remove only the source host latency, not the reverb's musical onset.
        if (latency < 0 || latency >= recorded) throw std::runtime_error("Invalid source latency");
        const int removedLatency=periodic?0:latency;
        const int length=recorded-removedLatency;
        juce::AudioBuffer<float> trimmed(4,length);
        for (int c=0;c<4;++c) trimmed.copyFrom(c,0,output,c,removedLatency,length);
        const int fade=periodic?0:std::min(fs/50,length);
        for (int i=0;i<fade;++i) for (int c=0;c<4;++c)
            trimmed.setSample(c,length-fade+i,trimmed.getSample(c,length-fade+i)*float(fade-1-i)/float(fade));
        std::unique_ptr<juce::OutputStream> stream=wav.createOutputStream();
        juce::WavAudioFormat wave;
        auto writer=wave.createWriterFor(stream,juce::AudioFormatWriterOptions{}.withSampleRate(fs).withNumChannels(4).withBitsPerSample(32).withSampleFormat(juce::AudioFormatWriterOptions::SampleFormat::floatingPoint));
        if (!writer || !writer->writeFromAudioSampleBuffer(trimmed,0,length)) throw std::runtime_error("WAV write failed");
        writer.reset();
        put("source_latency_samples",latency); put("source_latency_removed",removedLatency); put("samples",length); put("parameters",snapshot);
        put("tail_converged",allTailsQuiet); put("tail_threshold_db", double(config.getProperty("tail_db",-70.)));
        put("fade_samples",fade);
        if (!reportFile.replaceWithText(juce::JSON::toString(report,false))) throw std::runtime_error("Cannot save capture report");
        std::cout << "Captured " << jobNumber << "/" << config["jobs"].size() << " " << key << " seconds=" << double(length)/fs << " tail=" << allTailsQuiet << std::endl;
    }
}
} // namespace bigsky
