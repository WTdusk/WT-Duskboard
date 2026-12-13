#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_audio_formats/juce_audio_formats.h>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include "BigSkyCapture.h"

namespace {
constexpr int rate = 48000, block = 512;
juce::var object() { return juce::var(new juce::DynamicObject()); }
void set(juce::var &o, const char *key, const juce::var &value) { o.getDynamicObject()->setProperty(key, value); }

void writeWav(const juce::File &file, const juce::AudioBuffer<float> &audio) {
    std::unique_ptr<juce::OutputStream> stream = file.createOutputStream();
    juce::WavAudioFormat format;
    auto writer = format.createWriterFor(stream, juce::AudioFormatWriterOptions{}.withSampleRate(rate)
        .withNumChannels(audio.getNumChannels()).withBitsPerSample(32)
        .withSampleFormat(juce::AudioFormatWriterOptions::SampleFormat::floatingPoint));
    if (!writer || !writer->writeFromAudioSampleBuffer(audio, 0, audio.getNumSamples()))
        throw std::runtime_error("Cannot write WAV: " + file.getFullPathName().toStdString());
}

// External signals for either calibration or independent validation. Preserve
// the complete source snapshot so calibrated material cannot be mistaken for
// an independent holdout. Only the four verified common controls may change.
void references(juce::AudioPluginFormat &format,const juce::PluginDescription &description,const juce::File &spec) {
    const auto config=juce::JSON::parse(spec);
    const auto root=spec.getParentDirectory().getChildFile(config["output"].toString());
    if(root.exists() || !root.createDirectory()) throw std::runtime_error("Reference output must be new");
    juce::WavAudioFormat wav;
    std::unique_ptr<juce::AudioFormatReader> reader(wav.createReaderFor(spec.getParentDirectory().getChildFile(config["input"].toString()).createInputStream().release(),true));
    if(!reader || reader->numChannels!=2 || reader->sampleRate!=rate || reader->lengthInSamples>rate*120)
        throw std::runtime_error("Expected stereo 48 kHz reference input up to 120 seconds");
    const int samples=int(reader->lengthInSamples);
    juce::AudioBuffer<float> signal(2,samples);
    if(!reader->read(&signal,0,samples,0,true,true)) throw std::runtime_error("Cannot read reference input");
    juce::var jobs=config["jobs"];
    if(jobs.isVoid()) {
        jobs=juce::var(juce::Array<juce::var>{});
        for(int type=0;type<12;++type) {auto job=object();set(job,"type",type);set(job,"id",juce::String(type));jobs.append(job);}
    }
    if(!jobs.isArray() || jobs.size()<1 || jobs.size()>128) throw std::runtime_error("Invalid reference jobs");
    juce::StringArray ids;
    for(const auto &job:*jobs.getArray()) {
        const int type=int(job["type"]);const auto id=job["id"].toString();
        if(!job.isObject() || type<0 || type>=12 || id.isEmpty() || id.length()>100 ||
           id.containsAnyOf("/\\:.") || ids.contains(id)) throw std::runtime_error("Invalid or repeated reference ID");
        ids.add(id);
        juce::String error;
        auto instance=format.createInstanceFromDescription(description,rate,block,error);
        if(!instance) throw std::runtime_error(error.toStdString());
        auto &p=instance->getParameters(); const auto &m=bigsky::mapping[type];
        if(p.size()!=117) throw std::runtime_error("Source contract changed");
        std::vector<float> defaults;for(auto *param:p) defaults.push_back(param->getValue());
        p[0]->setValueNotifyingHost(1);p[1]->setValueNotifyingHost(float(type)/11);
        p[2]->setValueNotifyingHost(.5f);p[3]->setValueNotifyingHost(.5f);p[116]->setValueNotifyingHost(0);
        // Factory decay/tone/special controls. Remove pre-delay and modulation
        // to compare the measured core without arbitrary time/gain fitting.
        p[m.secondary]->setValueNotifyingHost(0);p[m.mod]->setValueNotifyingHost(0);
        const std::array<std::pair<int,const char *>,4> controls{{{m.decay,"decay"},{m.secondary,"secondary"},{m.tone,"tone"},{m.mod,"mod"}}};
        for(const auto &[index,field]:controls) if(job.hasProperty(field)) {
            const float value=float(job[field]);
            if(!std::isfinite(value) || value<0 || value>1) throw std::runtime_error("Invalid normalized reference control");
            p[index]->setValueNotifyingHost(value);
        }
        if(p[1]->getCurrentValueAsText().trim()!=m.name) throw std::runtime_error("Wrong source type");
        for(int i=4;i<116;++i) if(i!=m.decay && i!=m.secondary && i!=m.tone && i!=m.mod && p[i]->getValue()!=defaults[i])
            throw std::runtime_error("Reference changed special parameter");
        instance->setNonRealtime(true);instance->setRateAndBufferSizeDetails(rate,block);instance->prepareToPlay(rate,block);
        const int latency=instance->getLatencySamples();
        juce::AudioBuffer<float> work(2,block),output(2,samples+latency);juce::MidiBuffer midi;
        for(int pos=0;pos<rate*4;pos+=block) {work.setSize(2,std::min(block,rate*4-pos),false,false,true);work.clear();instance->processBlock(work,midi);}
        for(int pos=0;pos<samples+latency;pos+=block) {
            const int n=std::min(block,samples+latency-pos);work.setSize(2,n,false,false,true);work.clear();
            const int available=std::max(0,std::min(n,samples-pos));
            if(available) for(int c=0;c<2;++c) work.copyFrom(c,0,signal,c,pos,available);
            instance->processBlock(work,midi);
            for(int c=0;c<2;++c) output.copyFrom(c,pos,work,c,0,n);
        }
        juce::AudioBuffer<float> aligned(2,samples);
        for(int c=0;c<2;++c) aligned.copyFrom(c,0,output,c,latency,samples);
        writeWav(root.getChildFile(id+".wav"),aligned);
        auto metadata=object();set(metadata,"type",type);set(metadata,"source_latency_removed",latency);
        set(metadata,"job",job);set(metadata,"plugin_version",description.version);
        set(metadata,"purpose",config.getProperty("purpose","independent validation"));
        juce::var params(juce::Array<juce::var>{});
        for(auto *param:p) {auto item=object();set(item,"name",param->getName(128));set(item,"value",param->getValue());set(item,"text",param->getCurrentValueAsText());params.append(item);}
        set(metadata,"parameters",params);
        if(!root.getChildFile(id+".json").replaceWithText(juce::JSON::toString(metadata,false))) throw std::runtime_error("Cannot save reference metadata");
        instance->releaseResources();std::cout<<"Reference "<<id<<"\n"<<std::flush;
    }
}

juce::var audit(juce::AudioPluginFormat &format, const juce::PluginDescription &description,
                const juce::File &directory) {
    if (directory.exists()) throw std::runtime_error("Output folder already exists; choose a new folder");
    if (!directory.createDirectory()) throw std::runtime_error("Cannot create audit directory");
    juce::var result = object(), types(juce::Array<juce::var>{}), states(juce::Array<juce::var>{});
    set(result, "plugin", description.name); set(result, "version", description.version);
    set(result, "sample_rate", rate); set(result, "block_size", block);
    set(result, "method", "Mono IR = average of stereo output from a 0.25 Dirac sent to both inputs; fresh instance per state; no normalisation.");
    const std::array<float, 3> decays{0.f, .5f, 1.f};
    const std::array<float, 2> mods{0.f, 1.f};
    for (int typeIndex = 0; typeIndex < 12; ++typeIndex) {
        juce::var type = object();
        juce::String typeName;
        const auto typeDir = directory.getChildFile(juce::String(typeIndex).paddedLeft('0', 2));
        if (!typeDir.createDirectory()) throw std::runtime_error("Cannot create type directory");
        for (float decay : decays) for (float mod : mods) {
        juce::String error;
        auto plugin = format.createInstanceFromDescription(description, rate, block, error);
        if (!plugin) throw std::runtime_error(error.toStdString());
        auto &params = plugin->getParameters();
        if (params.size() != 117 || params[0]->getName(128) != "MIX" || params[1]->getName(128) != "EFFECT TYPE")
            throw std::runtime_error("BigSky parameter contract differs; refusing capture");
        params[1]->setValueNotifyingHost(float(typeIndex) / 11.f);
        typeName = params[1]->getCurrentValueAsText().trim();
        params[0]->setValueNotifyingHost(1.f);
        params[2]->setValueNotifyingHost(.5f); params[3]->setValueNotifyingHost(.5f);
        const juce::String prefix = params[1]->getCurrentValueAsText().trim().toUpperCase() + "_";
        int decayParam = -1, modParam = -1;
        for (auto *p : params) {
            const auto n = p->getName(128);
            if (n == prefix + "Decay" || n == prefix + "Time" || n == prefix + "DelayTime" ||
                n == prefix + "RoomSize") decayParam = p->getParameterIndex();
            if (n == prefix + "MOD" || n == prefix + "WowAndFlutter") modParam = p->getParameterIndex();
        }
        if (decayParam < 0 || modParam < 0) throw std::runtime_error("Missing common BigSky decay/mod controls");
        params[decayParam]->setValueNotifyingHost(decay);
        params[modParam]->setValueNotifyingHost(mod);
        plugin->setNonRealtime(true);
        plugin->setRateAndBufferSizeDetails(rate, block);
        plugin->prepareToPlay(rate, block);
        constexpr int seconds = 10;
        juce::AudioBuffer<float> work(2, block), output(1, seconds * rate);
        juce::MidiBuffer midi;
        // Settle smoothers and loading before the recorded input; then keep all response onset and host latency.
        for (int pos = 0; pos < rate * 2; pos += block) {
            work.clear(); plugin->processBlock(work, midi);
        }
        for (int pos = 0; pos < output.getNumSamples(); pos += block) {
            const int n = std::min(block, output.getNumSamples() - pos);
            work.setSize(2, n, false, false, true); work.clear();
            if (pos == 0) { work.setSample(0, 0, .25f); work.setSample(1, 0, .25f); }
            plugin->processBlock(work, midi);
            for (int i = 0; i < n; ++i) output.setSample(0, pos + i, .5f * (work.getSample(0, i) + work.getSample(1, i)) / .25f);
        }
        const auto stateName = "d" + juce::String(juce::roundToInt(decay * 100.f)).paddedLeft('0', 3) + "_m" + juce::String(juce::roundToInt(mod * 100.f)).paddedLeft('0', 3);
        const auto wav = typeDir.getChildFile(stateName + ".wav");
        writeWav(wav, output);
        juce::var state = object(); set(state, "type", typeName);
        set(state, "decay", decay); set(state, "mod", mod); set(state, "file", juce::String(juce::String(typeIndex).paddedLeft('0', 2) + "/" + wav.getFileName())); states.append(state);
        plugin->releaseResources();
        }
        set(type, "index", typeIndex); set(type, "name", typeName); types.append(type);
        std::cout << "Captured type " << typeIndex + 1 << "/12" << std::endl;
    }
    set(result, "types", types); set(result, "states", states);
    if (!directory.getChildFile("capture.json").replaceWithText(juce::JSON::toString(result, true)))
        throw std::runtime_error("Cannot write capture manifest");
    return result;
}

// Compare a fixed-default IR against a real, sustained input. This deliberately
// avoids changing type-specific parameters, pre-delay, tone or modulation.
void verify(juce::AudioPluginFormat &format, const juce::PluginDescription &description,
            const juce::File &directory) {
    if (directory.exists() || !directory.createDirectory())
        throw std::runtime_error("Verification needs a new output directory");
    juce::var report = object(), types(juce::Array<juce::var>{});
    set(report, "plugin", description.name); set(report, "version", description.version);
    set(report, "sample_rate", rate);
    set(report, "method", "Fresh instances; factory parameter values; full wet, unity input/output, bypass off; same mono input on both channels; stereo outputs preserved. No other parameters changed.");
    constexpr int samples = rate * 20;
    juce::AudioBuffer<float> test(2, samples); test.clear();
    for (int i = 0; i < rate * 2; ++i) {
        const double t = double(i) / rate;
        const double envelope = std::min(1.0, t * 100.0) * std::min(1.0, (2.0 - t) * 100.0);
        const float x = float(.15 * envelope * std::sin(2 * juce::MathConstants<double>::pi * 220.0 * t));
        test.setSample(0, i, x); test.setSample(1, i, x);
    }
    writeWav(directory.getChildFile("input.wav"), test);
    for (int typeIndex = 0; typeIndex < 12; ++typeIndex) {
        juce::var type = object(); set(type, "index", typeIndex);
        const auto sub = directory.getChildFile(juce::String(typeIndex).paddedLeft('0', 2));
        if (!sub.createDirectory()) throw std::runtime_error("Cannot create verification subdirectory");
        for (int trial = 0; trial < 3; ++trial) {
            juce::String error;
            auto plugin = format.createInstanceFromDescription(description, rate, block, error);
            if (!plugin) throw std::runtime_error(error.toStdString());
            auto &parameters = plugin->getParameters();
            if (parameters.size() != 117) throw std::runtime_error("Wrong parameter count");
            parameters[1]->setValueNotifyingHost(float(typeIndex) / 11.f);
            parameters[0]->setValueNotifyingHost(1.f);
            parameters[2]->setValueNotifyingHost(.5f); parameters[3]->setValueNotifyingHost(.5f);
            parameters[116]->setValueNotifyingHost(0.f);
            plugin->setNonRealtime(true); plugin->setRateAndBufferSizeDetails(rate, block);
            plugin->prepareToPlay(rate, block);
            juce::AudioBuffer<float> work(2, block), output(2, samples);
            juce::MidiBuffer midi;
            for (int pos = 0; pos < rate * 2; pos += block) { work.clear(); plugin->processBlock(work, midi); }
            if (trial == 0) {
                set(type, "name", parameters[1]->getCurrentValueAsText().trim());
                set(type, "latency_samples", plugin->getLatencySamples());
                juce::var values(juce::Array<juce::var>{});
                for (auto *p : parameters) {
                    juce::var item = object(); set(item, "name", p->getName(128));
                    set(item, "value", p->getValue()); set(item, "text", p->getCurrentValueAsText());
                    set(item, "reported_default", p->getDefaultValue()); values.append(item);
                }
                set(type, "parameters", values);
            }
            for (int pos = 0; pos < samples; pos += block) {
                const int n = std::min(block, samples - pos);
                work.setSize(2, n, false, false, true); work.clear();
                if (trial == 1) {
                    for (int c = 0; c < 2; ++c) work.copyFrom(c, 0, test, c, pos, n);
                } else if (pos == 0) {
                    work.setSample(0, 0, .25f); work.setSample(1, 0, .25f);
                }
                plugin->processBlock(work, midi);
                for (int c = 0; c < 2; ++c) output.copyFrom(c, pos, work, c, 0, n);
            }
            const char *name = trial == 0 ? "impulse.wav" : trial == 1 ? "reference.wav" : "repeat.wav";
            writeWav(sub.getChildFile(name), output);
            plugin->releaseResources();
        }
        types.append(type); set(report, "types", types);
        directory.getChildFile("verification.json").replaceWithText(juce::JSON::toString(report, false));
        std::cout << "Verified render " << typeIndex + 1 << "/12" << std::endl;
    }
}
}

namespace {
void restorePedalState(juce::AudioPluginInstance &instance, const juce::File &file) {
    juce::MemoryBlock processorState;
    if (!file.loadFileAsData(processorState) || processorState.isEmpty())
        throw std::runtime_error("Cannot read Pedal Lab test state");
    juce::XmlElement vst3State("VST3PluginState");
    vst3State.createNewChildElement("IComponent")->addTextElement(processorState.toBase64Encoding());
    juce::MemoryBlock wrapped;
    juce::AudioProcessor::copyXmlToBinary(vst3State, wrapped);
    instance.setStateInformation(wrapped.getData(), static_cast<int>(wrapped.getSize()));
    instance.setNonRealtime(true);
    instance.prepareToPlay(rate, block);
}

void verifyPedalState(juce::AudioPluginInstance &instance, const juce::File &file) {
    restorePedalState(instance, file);
    juce::AudioBuffer<float> audio(2, block);
    juce::MidiBuffer midi;
    for (int i = 0; i < 16; ++i) {
        audio.clear();
        instance.processBlock(audio, midi);
    }
    if (instance.getTailLengthSeconds() < 1.0)
        throw std::runtime_error("VST3 did not restore a pedal with a tail from the Library");

    double delayedPeak = 0.0;
    for (int i = 0; i < 100; ++i) {
        audio.clear();
        if (i == 0)
            audio.setSample(0, 0, .25f);
        instance.processBlock(audio, midi);
        if (i >= 3)
            delayedPeak = std::max({delayedPeak, double(audio.getMagnitude(0, 0, block)),
                                    double(audio.getMagnitude(1, 0, block))});
    }
    if (delayedPeak <= 1.e-4)
        throw std::runtime_error("The loaded VST3 produced no delayed audio");
    std::cout << "PASS VST3 restored the native Pack and rendered echo, peak=" << delayedPeak << '\n';
}

void verifyWardenState(juce::AudioPluginInstance &instance, const juce::File &file) {
    restorePedalState(instance, file);
    auto find = [&](const juce::String &name) -> juce::AudioProcessorParameter& {
        for (auto* parameter : instance.getParameters())
            if (parameter->getName(128) == name)
                return *parameter;
        throw std::runtime_error("Missing VST3 parameter: " + name.toStdString());
    };
    std::array<juce::AudioProcessorParameter*, 6> controls{};
    for (size_t i = 0; i < controls.size(); ++i) {
        controls[i] = &find("Slot 1 Parameter " + juce::String(int(i + 1)));
        if (std::abs(controls[i]->getValue() - (.21f + .07f * float(i))) > .001f)
            throw std::runtime_error("Warden control restoration failed");
    }
    auto& enabled = find("Pedal enabled");
    juce::AudioBuffer<float> audio(instance.getTotalNumOutputChannels(), block);
    juce::MidiBuffer midi;
    const auto input = [](int frame, int sample) {
        const float amplitude = frame < 48 ? .75f : .09f;
        return amplitude * std::sin(juce::MathConstants<float>::twoPi * sample / 64.f);
    };
    auto render = [&] {
        std::vector<float> result;
        for (int frame = 0; frame < 100; ++frame) {
            audio.clear();
            for (int sample = 0; sample < block; ++sample)
                audio.setSample(0, sample, input(frame, sample));
            instance.processBlock(audio, midi);
            for (int sample = 0; sample < block; ++sample) {
                const auto value = audio.getSample(0, sample);
                if (!std::isfinite(value))
                    throw std::runtime_error("Warden produced nonfinite audio");
                result.push_back(value);
            }
        }
        return result;
    };
    for (auto* control : controls)
        control->setValueNotifyingHost(.5f);
    for (auto* control : controls) {
        control->setValueNotifyingHost(0.f);
        const auto low = render();
        control->setValueNotifyingHost(1.f);
        const auto high = render();
        control->setValueNotifyingHost(.5f);
        double difference = 0;
        for (size_t i = 0; i < low.size(); ++i)
            difference += std::abs(high[i] - low[i]);
        if (difference < 0.1)
            throw std::runtime_error("Warden knob did not affect audio");
    }
    enabled.setValueNotifyingHost(0.f);
    const auto dry = render();
    for (int sample = 0; sample < block; ++sample)
        if (std::abs(dry[dry.size() - block + sample] - input(99, sample)) > 1.e-5f)
            throw std::runtime_error("Warden bypass did not return dry audio");
    std::cout << "PASS Warden VST3: six restored host parameters, six audio sweeps and bypass\n";
}

void verifyNamState(juce::AudioPluginInstance &instance, const juce::File &file) {
    restorePedalState(instance, file);
    auto findParameter = [&](const juce::String &name) {
        for (auto *parameter : instance.getParameters())
            if (parameter->getName(128) == name)
                return parameter;
        throw std::runtime_error("VST3 parameter is missing: " + name.toStdString());
    };
    auto *const level = findParameter("Level");
    auto *const enabled = findParameter("Pedal enabled");
    juce::AudioBuffer<float> audio(instance.getTotalNumOutputChannels(), block);
    juce::MidiBuffer midi;
    auto render = [&](float levelValue, bool active) {
        level->setValueNotifyingHost(levelValue);
        enabled->setValueNotifyingHost(active ? 1.f : 0.f);
        for (int frame = 0; frame < 28; ++frame) {
            audio.clear();
            for (int channel = 0; channel < instance.getTotalNumInputChannels(); ++channel)
                for (int i = 0; i < block; ++i)
                    audio.setSample(channel, i, .04f * std::sin(juce::MathConstants<float>::twoPi * i / 64.f));
            instance.processBlock(audio, midi);
        }
        return std::vector<float>(audio.getReadPointer(0), audio.getReadPointer(0) + block);
    };
    const auto unity = render(.75f, true);  // 0 dB in the installed slot's -36 to +12 dB range.
    const auto quiet = render(.625f, true); // -6 dB.
    const auto dry = render(.75f, false);
    double wetEnergy = 0.0;
    double difference = 0.0;
    for (size_t i = 0; i < unity.size(); ++i) {
        if (!std::isfinite(unity[i]) || !std::isfinite(quiet[i]) || !std::isfinite(dry[i]) ||
            std::abs(quiet[i] - unity[i] * std::pow(10.f, -.3f)) > 5.e-5f)
            throw std::runtime_error("NAM state did not restore with digital output gain");
        wetEnergy += double(unity[i]) * unity[i];
        difference += std::abs(unity[i] - dry[i]);
    }
    if (wetEnergy < 1.e-5 || difference < .1)
        throw std::runtime_error("NAM state produced silent or dry audio");
    std::cout << "PASS VST3 NAM " << file.getFileName() << ": restored wet audio and -6 dB output gain\n";
}
} // namespace

int main(int argc, char **argv) {
    if (argc != 2 && argc != 4) {
        std::cerr << "usage: PedalPluginProbe <plugin.vst3> [--capture <jobs.json> | --references <jobs.json> | --verify <new-output-folder> | --pedal-state <state-file> | --nam-state <state-file> | --warden-state <state-file>]\n";
        return 2;
    }
    juce::ScopedJuceInitialiser_GUI juceInit;
    juce::AudioPluginFormatManager formats;
    formats.addFormat(std::make_unique<juce::VST3PluginFormat>());
    juce::KnownPluginList known;
    auto format = formats.getFormat(0);
    juce::FileSearchPath searchPath(juce::File(argv[1]).getParentDirectory().getFullPathName());
    juce::PluginDirectoryScanner scanner(known, *format, searchPath, false, {});
    scanner.setFilesOrIdentifiersToScan({juce::File(argv[1]).getFullPathName()});
    juce::String scanning;
    while (scanner.scanNextFile(false, scanning)) {}
    if (known.getTypes().isEmpty()) {
        std::cerr << "cannot inspect VST3: " << argv[1] << "\n";
        return 1;
    }
    const auto description = known.getTypes().getFirst();
    juce::String error;
    std::cout << "name=" << description.name << "\n"
              << "manufacturer=" << description.manufacturerName << "\n"
              << "version=" << description.version << "\n"
              << "identifier=" << description.fileOrIdentifier << "\n";
    auto instance = format->createInstanceFromDescription(description, 48000.0, 512, error);
    if (!instance) {
        std::cerr << "cannot instantiate: " << error << "\n";
        return 1;
    }
    std::cout << "inputs=" << instance->getTotalNumInputChannels()
              << " outputs=" << instance->getTotalNumOutputChannels() << "\n"
              << "parameters=" << instance->getParameters().size() << "\n";
    for (auto *parameter : instance->getParameters()) {
        std::cout << "param index=" << parameter->getParameterIndex()
                  << " name=" << parameter->getName(128)
              << " label=" << parameter->getLabel()
                  << " value=" << parameter->getValue()
                  << " text=" << parameter->getCurrentValueAsText() << "\n";
    }
    if (argc == 4) {
        try {
            const auto output = juce::File::getCurrentWorkingDirectory().getChildFile(argv[3]);
            if (juce::String(argv[2]) == "--pedal-state") {
                verifyPedalState(*instance, output);
                return 0;
            }
            if (juce::String(argv[2]) == "--warden-state") {
                verifyWardenState(*instance, output);
                return 0;
            }
            if (juce::String(argv[2]) == "--nam-state") {
                verifyNamState(*instance, output);
                return 0;
            }
            instance.reset();
            if (juce::String(argv[2]) == "--capture") bigsky::capture(*format, description, output);
            else if (juce::String(argv[2]) == "--references") references(*format,description,output);
            else if (juce::String(argv[2]) == "--verify") verify(*format, description, output);
            else if (juce::String(argv[2]) == "--audit") throw std::runtime_error("Obsolete sampler disabled; use --capture with explicit verified parameter mappings");
            else throw std::runtime_error("Unknown command");
        } catch (const std::exception &e) { std::cerr << e.what() << '\n'; return 1; }
    }
    return 0;
}
