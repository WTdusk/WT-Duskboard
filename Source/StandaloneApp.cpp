#include "PluginEditor.h"
#include <juce_gui_extra/juce_gui_extra.h>
#include <juce_audio_plugin_client/Standalone/juce_StandaloneFilterWindow.h>
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <dwmapi.h>

namespace {
using namespace pedal::ui::colour;

class StandaloneWindow final : public juce::DocumentWindow {
  public:
    explicit StandaloneWindow(juce::PropertySet &settings)
        : DocumentWindow(JucePlugin_Name, header, 0, false), holder(&settings, false) {
        setTitleBarHeight(0);
        setResizable(true, false);
        createEditor();

        centreWithSize(getWidth(), getHeight());
        const juce::Point<int> saved(settings.getIntValue("windowX", getX()),
                                     settings.getIntValue("windowY", getY()));
        const auto wanted = getBounds().withPosition(saved);
        if (auto *display = juce::Desktop::getInstance().getDisplays().getDisplayForRect(wanted)) {
            const auto frame = wanted.constrainedWithin(display->userBounds.toNearestInt());
            setTopLeftPosition(frame.getPosition());
        }
        addToDesktop();
        if (auto *peer = getPeer()) {
            const COLORREF border = RGB(lineStrong.getRed(), lineStrong.getGreen(), lineStrong.getBlue());
            DwmSetWindowAttribute(static_cast<HWND>(peer->getNativeHandle()), DWMWA_BORDER_COLOR, &border,
                                  sizeof(border));
        }
        setVisible(true);
    }

    ~StandaloneWindow() override {
        if (auto *settings = holder.settings.get()) {
            settings->setValue("windowX", getX());
            settings->setValue("windowY", getY());
        }
        holder.stopPlaying();
        clearContentComponent();
    }

    void closeButtonPressed() override { juce::JUCEApplication::getInstance()->systemRequestedQuit(); }
    void save() { holder.savePluginState(); }

  private:
    juce::StandalonePluginHolder holder;
    juce::ComponentDragger windowDragger;
    bool draggingHeader = false;

    void createEditor() {
        auto *editor = static_cast<PedalEditor *>(holder.processor->createEditorIfNeeded());
        editor->setResizable(true, false);
        editor->addMouseListener(this, false);

        SettingsPanel::Standalone services;
        services.devices = &holder.deviceManager;
        if (holder.getProcessorHasPotentialFeedbackLoop())
            services.muteInput = &holder.getMuteInputValue();
        services.inputs = holder.getNumInputChannels();
        services.outputs = holder.getNumOutputChannels();
        services.midiOutput = holder.processor->producesMidi();
        services.minimise = [this] { setMinimised(true); };
        services.close = [this] { closeButtonPressed(); };
        services.saveState = [this] { holder.askUserToSaveState(); };
        services.loadState = [this] { holder.askUserToLoadState(); };
        services.reset = [safe = juce::Component::SafePointer<StandaloneWindow>(this)] {
            juce::MessageManager::callAsync([safe] {
                if (safe)
                    safe->resetSession();
            });
        };
        editor->attachStandalone(std::move(services));

        const auto border = getContentComponentBorder();
        if (auto *limits = editor->getConstrainer())
            setResizeLimits(limits->getMinimumWidth() + border.getLeftAndRight(),
                            limits->getMinimumHeight() + border.getTopAndBottom(),
                            limits->getMaximumWidth() + border.getLeftAndRight(),
                            limits->getMaximumHeight() + border.getTopAndBottom());
        setContentOwned(editor, true);
    }

    void resetSession() {
        holder.stopPlaying();
        clearContentComponent();
        holder.deletePlugin();
        if (auto *settings = holder.settings.get())
            settings->removeValue("filterState");
        holder.createPlugin();
        createEditor();
        holder.startPlaying();
    }

    void mouseDown(const juce::MouseEvent &event) override {
        draggingHeader = event.originalComponent == getContentComponent() && event.mods.isLeftButtonDown() &&
                         event.y < 58;
        if (draggingHeader)
            windowDragger.startDraggingComponent(this, event);
    }

    void mouseDrag(const juce::MouseEvent &event) override {
        if (draggingHeader)
            windowDragger.dragComponent(this, event, nullptr);
    }

    void mouseUp(const juce::MouseEvent &) override { draggingHeader = false; }
};

class PedalLabApplication final : public juce::JUCEApplication {
  public:
    const juce::String getApplicationName() override { return JucePlugin_Name; }
    const juce::String getApplicationVersion() override { return JucePlugin_VersionString; }
    bool moreThanOneInstanceAllowed() override { return true; }

    void initialise(const juce::String &) override {
        juce::PropertiesFile::Options store;
        store.applicationName = getApplicationName();
        store.filenameSuffix = ".settings";
        store.folderName = juce::SystemStats::getEnvironmentVariable("PEDAL_LAB_SETTINGS_DIR", {});
        settings.setStorageParameters(store);
        juce::LookAndFeel::setDefaultLookAndFeel(&look);
        window = std::make_unique<StandaloneWindow>(*settings.getUserSettings());
    }

    void shutdown() override {
        window.reset();
        settings.saveIfNeeded();
        juce::LookAndFeel::setDefaultLookAndFeel(nullptr);
    }

    void systemRequestedQuit() override {
        if (juce::ModalComponentManager::getInstance()->cancelAllModalComponents()) {
            juce::Timer::callAfterDelay(100, [this] { systemRequestedQuit(); });
            return;
        }
        window->save();
        quit();
    }

  private:
    PedalLook look;
    juce::ApplicationProperties settings;
    std::unique_ptr<StandaloneWindow> window;
};
} // namespace

JUCE_CREATE_APPLICATION_DEFINE(PedalLabApplication)
