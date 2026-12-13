#pragma once
static int irRuntimeTests(const juce::File &folder,const juce::File &previews) {
    PedalProcessor p;p.setLibrary(folder);
    p.setPlayConfigDetails(2,2,48000,512);p.prepareToPlay(48000,512);
    juce::AudioBuffer<float> b(2,512);juce::MidiBuffer midi;
    auto set=[&](const char *role,float value) {setParameter(p,PedalProcessor::paramIDForSlot(0,role).toRawUTF8(),value);};
    auto process=[&](int offset) {
        for(int i=0;i<512;++i) {
            b.setSample(0,i,signal(offset+i,48000));
            b.setSample(1,i,.7f*signal(offset+i+17,48000));
        }
        trackAudioAllocations=true;p.processBlock(b,midi);trackAudioAllocations=false;
        for(int c=0;c<2;++c) for(int i=0;i<512;++i) check(std::isfinite(b.getSample(c,i)),"Real IR host produced nonfinite audio");
    };
    auto wait=[&](int type) {
        const auto started=std::chrono::steady_clock::now();
        while(std::chrono::steady_clock::now()-started<std::chrono::seconds(120)) {
            process(0);
            const auto nodes=p.chainSnapshot();
            check(!nodes.empty(),"Rapid Type deleted the node");
            check(!nodes.front().failed,"Type loading failed");
            if(nodes.front().activeIRType==type && !nodes.front().loading) return;
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        throw std::runtime_error("Real IR Type load timed out");
    };
    p.loadPack(folder,true);
    // Change the first request while expensive uncached preparation is active.
    for(int i=0;i<40;++i) {set("ir_type",float((i*7)%12));process(i*512);std::this_thread::sleep_for(std::chrono::milliseconds(12));}
    set("ir_type",8);wait(8);
    check(p.loadedInfo().hasIR,"Real IR pack missing");
    const auto identity=p.chainSnapshot().front();
    const auto bank=juce::JSON::parse(folder.getChildFile("ir/bank.json"));
    for(int type=0;type<12;++type) {
        set("ir_type",float(type));wait(type);
        const auto defaults=(*bank["types"].getArray())[type]["defaults"];
        set("gain",float(defaults[0])*99);set("tone",float(defaults[2])*99);
        set("aux1",float(defaults[1])*100);set("aux2",float(defaults[3])*100);set("mix",100);
        double energy=0,totalMs=0,maxMs=0;int blocks=0;
        for(int pos=0;pos<48000*8;pos+=512) {
            const auto before=std::chrono::steady_clock::now();process(pos);
            const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-before).count();
            totalMs+=ms;maxMs=std::max(maxMs,ms);++blocks;
            for(int c=0;c<2;++c) for(int i=0;i<512;++i) energy+=double(b.getSample(c,i))*b.getSample(c,i);
        }
        check(energy>1.e-8,"Real IR Type was silent");
        const auto current=p.chainSnapshot().front();
        check(current.instanceID==identity.instanceID && current.slotIndex==identity.slotIndex,"Type changed stable identity");
        std::cout<<"PASS real IR Type "<<type<<" energy="<<energy<<" mean512_ms="<<totalMs/blocks<<" max512_ms="<<maxMs<<std::endl;
    }
    // Stress superseding requests again with an existing playing engine.
    for(int i=0;i<60;++i) {set("ir_type",float((i*5)%12));process(i*512);std::this_thread::sleep_for(std::chrono::milliseconds(12));}
    set("ir_type",8);wait(8);
    check(trackedAudioAllocations==0,"Real IR host callback allocated");
    p.setBoardMode(true);savePreview(p,previews.getChildFile("bigsky-board.png"));
    p.openRouting();p.setBoardMode(false);savePreview(p,previews.getChildFile("bigsky-canvas.png"));
    {
        std::unique_ptr<juce::AudioProcessorEditor> editor(p.createEditor());
        auto *canvas=findComponent(*editor,"free-routing");
        check(canvas && canvas->isVisible() && canvas->getWidth()>400 && canvas->getHeight()>200,"Reopened IR canvas requires a window resize");
        check(findComponent(*canvas,"quick-"+identity.instanceID+"-ir_type")!=nullptr,"Real IR canvas lost its Type control");
    }
    std::cout<<"PASS real IR pack: all 12 types audible/finite, initial and active rapid switching, latest Type committed, UUID/slot retained, monitored callback new=0. Timings are local observations only."<<std::endl;
    return 0;
}
// Included by HostCheck after its common helpers. Uses a tiny generated matrix
// fixture, so automation/state/routing tests do not depend on the source VST.
static int irHostTests(const juce::File &folder,const juce::File &previews) {
    PedalProcessor p;
    p.setLibrary(folder);
    p.setPlayConfigDetails(2,2,48000,128);p.prepareToPlay(48000,128);p.setNonRealtime(true);
    p.loadPack(folder,true);
    juce::AudioBuffer<float> b(2,128);juce::MidiBuffer midi;
    b.clear();p.processBlock(b,midi);
    check(p.loadedInfo().hasIR,"IR pack did not load through host");
    {
        auto bank=juce::JSON::parse(folder.getChildFile("ir/bank.json"));
        auto type=(*bank["types"].getArray())[8];
        juce::var direct(new juce::DynamicObject());
        direct.getDynamicObject()->setProperty("delay_samples",0);
        direct.getDynamicObject()->setProperty("gains",juce::var(juce::Array<juce::var>{.05,.05}));
        type.getDynamicObject()->setProperty("direct_path",direct);
        type.getDynamicObject()->setProperty("predelay_ms",juce::var(juce::Array<juce::var>{0.,.125,2.}));
        previews.createDirectory();
        const auto manifest=previews.getChildFile("direct-bank.json");
        check(manifest.replaceWithText(juce::JSON::toString(bank,false)),"Cannot write direct-path fixture");
        pedal::IRPedal engine;
        const auto assetRoot=std::filesystem::path(folder.getFullPathName().toWideCharPointer());
        engine.load(assetRoot,std::filesystem::path(manifest.getFullPathName().toWideCharPointer()),{},8);
        std::array<float,128> l{},r{},ol{},orr{};l[0]=1;
        pedal::IRPedal::Controls controls{8,.5f,.5f,1,0,1};
        engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);
        for(int i=0;i<128;++i) {
            check(std::abs(ol[i]-(i==0 || i==96?.05f:0.f))<1e-6f,"Pre-delay moved or duplicated the direct path");
            check(std::abs(orr[i]-(i==96?.02f:0.f))<1e-6f,"Pre-delay lost the stereo wet path");
        }
        // Reuse the same object with a different uncached type/manifest.
        engine.load(assetRoot,assetRoot/"ir/bank.json",{},7);
        controls.type=7;controls.secondary=0;
        engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);
        check(engine.loadedType()==7 && std::abs(ol[0]-.1f)<1e-6f && std::abs(orr[0]-.02f)<1e-6f,"IR reload retained the previous type data");
        // Cached and uncached requests must both honour cancellation without
        // replacing the running engine. Keep a second owner to ensure a hit.
        pedal::IRPedal cacheOwner;cacheOwner.load(assetRoot,assetRoot/"ir/bank.json",{},8);
        for(int requested:{8,6}) {
            bool cancelled=false;int calls=0;
            try {engine.load(assetRoot,assetRoot/"ir/bank.json",[&](int){return ++calls<2;},requested);}
            catch(const std::exception &e) {cancelled=std::string(e.what())=="Loading cancelled";}
            check(cancelled && calls>=2 && engine.loadedType()==7,"IR cancellation replaced current data or ignored cache hit");
        }
        // Calibrated modulation must leave Mod=0 and the separate direct
        // path intact, and reject malformed rates/curves before installation.
        juce::var mod(new juce::DynamicObject());
        mod.getDynamicObject()->setProperty("shape","diffuse");
        mod.getDynamicObject()->setProperty("rate_hz",.5);
        mod.getDynamicObject()->setProperty("depth_ms",juce::var(juce::Array<juce::var>{0.,1.,2.}));
        type.getDynamicObject()->setProperty("modulation",mod);
        const auto modManifest=previews.getChildFile("mod-bank.json");
        check(modManifest.replaceWithText(juce::JSON::toString(bank,false)),"Cannot write modulation fixture");
        engine.load(assetRoot,std::filesystem::path(modManifest.getFullPathName().toWideCharPointer()),{},8);
        controls.type=8;controls.secondary=1;controls.mod=0;
        engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);
        for(int i=0;i<128;++i) {
            check(std::abs(ol[i]-(i==0 || i==96?.05f:0.f))<1e-6f,"Calibrated Mod=0 changed the matrix");
            check(std::abs(orr[i]-(i==96?.02f:0.f))<1e-6f,"Calibrated Mod=0 changed stereo");
        }
        engine.load(assetRoot,std::filesystem::path(modManifest.getFullPathName().toWideCharPointer()),{},8);
        controls.mod=1;
        trackAudioAllocations=true;engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);trackAudioAllocations=false;
        for(int i=0;i<128;++i) {
            check(std::abs(ol[i]-(i==0?.05f:0.f))<1e-6f && std::abs(orr[i])<1e-6f,"Calibrated Mod moved direct path or lost delay");
        }
        for(int invalid=0;invalid<3;++invalid) {
            mod.getDynamicObject()->setProperty("rate_hz",invalid==0?0.:.5);
            mod.getDynamicObject()->setProperty("depth_ms",juce::var(invalid==1?
                juce::Array<juce::var>{0.,3.,2.}:invalid==2?juce::Array<juce::var>{0.,1.,21.}:juce::Array<juce::var>{0.,1.,2.}));
            check(modManifest.replaceWithText(juce::JSON::toString(bank,false)),"Cannot write invalid modulation fixture");
            bool rejected=false;
            try {engine.load(assetRoot,std::filesystem::path(modManifest.getFullPathName().toWideCharPointer()),{},8);} catch(const std::exception &) {rejected=true;}
            check(rejected && engine.loadedType()==8,"Invalid modulation calibration was accepted");
        }
        type.getDynamicObject()->removeProperty("modulation");controls.mod=0;
        // Swell source calibration: antiphase alone does not trigger the
        // envelope, which starts open. A mid onset must gate BOTH channels.
        auto swellType=(*bank["types"].getArray())[11];
        swellType.getDynamicObject()->setProperty("direct_path",direct);
        swellType.getDynamicObject()->setProperty("predelay_ms",juce::var(juce::Array<juce::var>{0.,.125,2.}));
        const auto swellManifest=previews.getChildFile("swell-side-bank.json");
        check(swellManifest.replaceWithText(juce::JSON::toString(bank,false)),"Cannot write Swell side fixture");
        engine.load(assetRoot,std::filesystem::path(swellManifest.getFullPathName().toWideCharPointer()),{},11);
        r[0]=-1;controls.type=11;controls.secondary=1;
        trackAudioAllocations=true;engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);trackAudioAllocations=false;
        for(int i=0;i<128;++i) {
            const float left=i==0?.05f:i==96?.02f:0.f;
            const float right=i==0?-.05f:i==96?-.01f:0.f;
            check(std::abs(ol[i]-left)<1e-6f && std::abs(orr[i]-right)<1e-6f,"Swell gated stereo side or moved its direct path");
        }
        engine.load(assetRoot,std::filesystem::path(swellManifest.getFullPathName().toWideCharPointer()),{},11);
        r[0]=1;
        engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);
        check(std::abs(ol[0])<1e-5f && std::abs(orr[0])<1e-5f,"Swell failed to suppress a fresh mono attack");
        engine.load(assetRoot,std::filesystem::path(swellManifest.getFullPathName().toWideCharPointer()),{},11);
        r[0]=0; // Mid trigger with an independent side component.
        engine.process(l.data(),r.data(),ol.data(),orr.data(),128,controls);
        check(std::abs(ol[0])<1e-5f && std::abs(orr[0])<1e-5f,"Triggered Swell permanently bypassed the side component");
    }
    auto set=[&](const char *role,float value) {setParameter(p,PedalProcessor::paramIDForSlot(0,role).toRawUTF8(),value);};
    auto render=[&](int blocks,bool verify) {
        for(int block=0;block<blocks;++block) {
            for(int i=0;i<128;++i) {b.setSample(0,i,.2f);b.setSample(1,i,-.1f);}
            trackAudioAllocations=true;p.processBlock(b,midi);trackAudioAllocations=false;
            if(verify) for(int i=0;i<128;++i) {
                check(std::abs(b.getSample(0,i)-.017f)<1.e-5f,"Independent IR left input/output matrix was collapsed");
                check(std::abs(b.getSample(1,i)+.004f)<1.e-5f,"Independent IR right input/output matrix was collapsed");
            }
        }
    };
    set("mix",100);set("aux1",0);set("aux2",0);set("level",0);
    render(120,false);render(8,true);
    check(trackedAudioAllocations==0,"IR host callback allocated");
    for(double sampleRate:{32000.,44100.,88200.,96000.,192000.}) {
        p.setPlayConfigDetails(2,2,sampleRate,513);p.prepareToPlay(sampleRate,513);
        for(int block=0;block<400;++block) {
            const int count=block%3==0?1:block%3==1?127:513;
            b.setSize(2,count);
            for(int i=0;i<count;++i) {b.setSample(0,i,.2f);b.setSample(1,i,-.1f);}
            trackAudioAllocations=true;p.processBlock(b,midi);trackAudioAllocations=false;
            if(block>380) for(int i=0;i<count;++i) {
                check(std::abs(b.getSample(0,i)-.017f)<2e-5f && std::abs(b.getSample(1,i)+.004f)<2e-5f,"IR sample-rate conversion collapsed stereo or changed matrix gain");
            }
        }
    }
    check(trackedAudioAllocations==0,"IR sample-rate conversion allocated in callback");
    p.setPlayConfigDetails(2,2,48000,128);p.prepareToPlay(48000,128);b.setSize(2,128);
    auto *legacy=p.parameters.getParameter("mode");
    check(legacy->getNumSteps()==4,"IR changed the legacy mode normalization");
    const auto id=p.chainSnapshot().front().instanceID;
    const int slot=p.chainSnapshot().front().slotIndex;
    p.openRouting();p.setBoardMode(true);render(30,false);render(8,true);
    p.setBoardMode(false);render(30,false);render(8,true);
    set("ir_type",11);
    // The existing loader prepares only the selected type off the audio thread.
    for(int tries=0;tries<100;++tries) {
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
        b.clear();p.processBlock(b,midi);
        if(!p.chainSnapshot().front().loading && tries>2) break;
    }
    render(120,false);render(8,false);
    juce::MemoryBlock state;p.getStateInformation(state);
    PedalProcessor restored;restored.setPlayConfigDetails(2,2,48000,128);restored.prepareToPlay(48000,128);restored.setNonRealtime(true);
    restored.setStateInformation(state.getData(),int(state.getSize()));b.clear();restored.processBlock(b,midi);
    check(restored.chainSnapshot().front().instanceID==id && restored.chainSnapshot().front().slotIndex==slot,"IR state changed UUID/slot");
    check(restored.readSlotParameters(slot).irType==11 && restored.readSlotParameters(slot).mix==100,"IR controls did not restore");
    check(restored.loadedInfo().hasIR && restored.getTailLengthSeconds()>0,"IR state lost engine or host tail");
    juce::String error;
    std::vector<std::string> selected{id.toStdString()};
    check(p.copyRoutingSelection(selected,error),"IR clipboard copy failed");
    const auto pasted = p.pasteRoutingSelection(600, 600, error);
    check(!pasted.empty(), ("IR clipboard paste failed: " + error).toRawUTF8());
    check(p.chainSnapshot().size()==2,"IR paste did not create independent instance");
    const int copy=p.chainSnapshot().back().slotIndex;
    check(copy!=slot && p.readSlotParameters(copy).irType==11 && p.readSlotParameters(copy).mix==100,"IR paste lost independent controls");
    check(p.undo(),"IR paste undo failed");
    check(p.chainSnapshot().size()==1,"IR paste undo lost original");
    check(p.redo(),"IR paste redo failed");
    set("ir_type",8);set("mix",30);
    p.setBoardMode(true);
    savePreview(p,previews.getChildFile("ir-board.png"));
    PedalLook look;
    auto node=p.chainSnapshot().front();
    PedalStompboxComponent card(p,node,{},0,1);
    card.setLookAndFeel(&look);card.setBounds(20,20,800,620);
    juce::Component surface;surface.setBounds(0,0,1800,1500);surface.setVisible(true);surface.addAndMakeVisible(card);
    previews.createDirectory();
    {
        auto stream=previews.getChildFile("ir-common-controls.png").createOutputStream();
        check(stream!=nullptr,"Cannot write IR hardware preview");stream->setPosition(0);stream->truncate();
        juce::PNGImageFormat png;
        check(png.writeImageToStream(card.createComponentSnapshot(card.getLocalBounds(),true,1.5f),*stream),"Cannot encode IR hardware preview");
    }
    for(float scale:{.2f,.5f,1.f,2.f}) {
        card.setTransform(juce::AffineTransform::scale(scale));
        for(const auto &hardware:node.info.visual.hardware) {
            auto *control=findComponent(card,"hardware-"+juce::String(hardware.id));
            check(control!=nullptr,"IR physical control missing");
            const auto point=surface.getLocalPoint(control,control->getLocalBounds().getCentre());
            check(surface.getComponentAt(point)==control,"IR physical control zoom hit mismatch");
            for(size_t index=0;index<hardware.choiceLabels.size();++index) {
                auto *label=dynamic_cast<juce::Button*>(findComponent(card,"hardware-"+juce::String(hardware.id)+"-choice-"+juce::String(int(index))));
                check(label!=nullptr,"Missing clickable rotary choice name");
                const auto point=surface.getLocalPoint(label,label->getLocalBounds().getCentre());
                check(surface.getComponentAt(point)==label,"Rotary name zoom hit mismatch");
                label->onClick();
                check(p.readSlotParameters(slot).irType==int(index),"Rotary name selected wrong host identity");
            }
        }
    }
    card.setTransform({});
    auto *type=dynamic_cast<juce::Slider*>(findComponent(card,"hardware-ir_type"));
    check(type!=nullptr,"Missing rotary Type");
    type->setValue(0,juce::sendNotificationSync);
    const auto origin=type->getLocalBounds().getCentre().toFloat();
    auto event=[&](float distance,bool dragged) {
        return juce::MouseEvent(juce::Desktop::getInstance().getMainMouseSource(),origin.translated(distance,0),
            juce::ModifierKeys(juce::ModifierKeys::leftButtonModifier),1,0,0,0,0,type,type,
            juce::Time::getCurrentTime(),origin,juce::Time::getCurrentTime(),1,dragged);
    };
    type->mouseDown(event(0,false));
    for(int step=1;step<=8;++step) type->mouseDrag(event(float(step*10),true));
    check(type->getValue()>=8,"Rotary drag stalled or needs excessive movement");
    type->mouseUp(event(80,true));
    // Loading transitions must not destroy the control being dragged in either view.
    for(bool board:{true,false}) {
        p.setBoardMode(board);
        std::unique_ptr<juce::AudioProcessorEditor> editor(p.createEditor());
        if(!board) {
            auto *canvas=dynamic_cast<RoutingCanvas*>(findComponent(*editor,"free-routing"));
            check(canvas!=nullptr,"Missing routing canvas");
            auto *quick=findComponent(*canvas,"quick-"+id+"-ir_type");
            check(quick!=nullptr,"Missing quick Type");
            auto *parent=quick->getParentComponent();
            parent->mouseDown(juce::MouseEvent(juce::Desktop::getInstance().getMainMouseSource(),{5,5},
                juce::ModifierKeys(juce::ModifierKeys::leftButtonModifier),1,0,0,0,0,parent,parent,
                juce::Time::getCurrentTime(),{5,5},juce::Time::getCurrentTime(),1,false));
            canvas->refresh();
        }
        auto *slider=findComponent(*editor,"hardware-ir_type");
        check(slider!=nullptr,"Missing Type in selected view");
        juce::Component::SafePointer<juce::Component> identity(slider);
        for(int index:{0,5,11,8}) {
            set("ir_type",float(index));
            for(int spin=0;spin<70;++spin) {
#if JUCE_WINDOWS
                MSG message;
                while(PeekMessage(&message,nullptr,0,0,PM_REMOVE)) {TranslateMessage(&message);DispatchMessage(&message);}
#endif
                juce::Timer::callPendingTimersSynchronously();
                b.clear();p.processBlock(b,midi);juce::Thread::sleep(2);
            }
            check(identity && findComponent(*editor,"hardware-ir_type")==identity.getComponent(),"Loading rebuilt the active Type control");
        }
    }
    card.setLookAndFeel(nullptr);
    std::cout<<"PASS IR host: true stereo matrix, direct-path/pre-delay separation, reload, six sample rates, variable blocks, legacy mode, callback allocations, both views, type loading, state, clipboard, undo/redo, scaled hardware and host tail\n";
    return 0;
}
