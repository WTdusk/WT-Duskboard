#include "SettingsPanel.h"

namespace {
using namespace pedal::ui::colour;
}

class SettingsPanel::AudioPage final : public juce::Component {
  public:
    explicit AudioPage(const Standalone &host)
        : devices(*host.devices, 0, host.inputs, 0, host.outputs, true, host.midiOutput, true, false) {
        setComponentID("settings-audio-page");
        if (host.muteInput != nullptr) {
            mute.setComponentID("settings-mute-input");
            mute.getToggleStateValue().referTo(*host.muteInput);
            mute.setTooltip("Mute input to prevent feedback between the microphone and speakers.");
            addAndMakeVisible(mute);
        }
        devices.setItemHeight(30);
        viewport.setViewedComponent(&devices, false);
        viewport.setScrollBarsShown(true, false);
        addAndMakeVisible(viewport);
    }

    ~AudioPage() override { viewport.setViewedComponent(nullptr, false); }

    void resized() override {
        auto area = getLocalBounds();
        if (mute.isVisible()) {
            mute.setBounds(area.removeFromTop(32));
            area.removeFromTop(8);
        }
        viewport.setBounds(area);
        devices.setSize(std::max(0, viewport.getMaximumVisibleWidth() - viewport.getScrollBarThickness()),
                        devices.getHeight());
    }

  private:
    juce::AudioDeviceSelectorComponent devices;
    juce::Viewport viewport;
    juce::ToggleButton mute{"Mute audio input to prevent feedback"};
};

SettingsPanel::SettingsPanel(const Standalone &host) : standalone(host) {
    setComponentID("settings-dialog");
    setWantsKeyboardFocus(true);
    setFocusContainerType(FocusContainerType::keyboardFocusContainer);
    for (auto *button : {&audio, &library, &session, &done, &chooseFolder, &refresh, &openFolder, &saveState,
                         &loadState, &reset}) {
        button->getProperties().set("ui", "ghost");
        addChildComponent(*button);
    }
    audio.setComponentID("settings-audio");
    library.setComponentID("settings-library");
    session.setComponentID("settings-session");
    chooseFolder.setComponentID("settings-choose-folder");
    refresh.setComponentID("settings-refresh-library");
    openFolder.setComponentID("settings-open-library");
    done.setComponentID("settings-done");
    saveState.setComponentID("settings-save-state");
    done.getProperties().set("ui", "primary");
    audio.onClick = [this] { showPage(Page::Audio); };
    library.onClick = [this] { showPage(Page::Library); };
    session.onClick = [this] { showPage(Page::Session); };
    done.onClick = [this] { if (onDismiss) onDismiss(); };
    saveState.onClick = host.saveState;
    loadState.onClick = host.loadState;
    reset.onClick = host.reset;
    reset.setColour(juce::TextButton::textColourOffId, actionDangerInk);
    audio.setVisible(host.devices != nullptr);
    session.setVisible(bool(host.saveState));
    library.setVisible(audio.isVisible() || session.isVisible());
    done.setVisible(true);
    for (auto *label : {&folderCaption, &libraryError}) {
        label->setFont(pedal::ui::text(13.f));
        label->setColour(juce::Label::textColourId, label == &libraryError ? danger : inkSoft);
        addChildComponent(*label);
    }
    folderCaption.setText("Shared folder for all WT Duskboard instances", juce::dontSendNotification);
    folderPath.setComponentID("settings-library-path");
    folderPath.setReadOnly(true);
    folderPath.setFont(pedal::ui::text(14.f));
    addChildComponent(folderPath);
    showPage(Page::Library);
}

SettingsPanel::~SettingsPanel() = default;

void SettingsPanel::setLibraryFolder(const juce::File &path, const juce::String &error) {
    folderPath.setText(path == juce::File() ? "No Library folder selected" : path.getFullPathName(), false);
    folderPath.setTooltip(path.getFullPathName());
    openFolder.setEnabled(path.isDirectory());
    libraryError.setText(error, juce::dontSendNotification);
    libraryError.setTooltip(error);
}

void SettingsPanel::showPage(Page page) {
    current = page;
    if (current == Page::Audio && !audioPage) {
        audioPage = std::make_unique<AudioPage>(standalone);
        addChildComponent(*audioPage);
    }
    audio.setToggleState(current == Page::Audio, juce::dontSendNotification);
    library.setToggleState(current == Page::Library, juce::dontSendNotification);
    session.setToggleState(current == Page::Session, juce::dontSendNotification);
    for (auto *c : std::initializer_list<juce::Component *>{&folderCaption, &folderPath, &libraryError,
                                                            &chooseFolder, &refresh, &openFolder})
        c->setVisible(current == Page::Library);
    for (auto *c : {&saveState, &loadState, &reset})
        c->setVisible(current == Page::Session);
    if (audioPage)
        audioPage->setVisible(current == Page::Audio);
    resized();
    repaint();
}

void SettingsPanel::mouseDown(const juce::MouseEvent &event) {
    if (!frame.contains(event.getPosition()) && onDismiss)
        onDismiss();
}

void SettingsPanel::resized() {
    const bool hasNavigation = library.isVisible();
    frame = getLocalBounds().withSizeKeepingCentre(std::min(hasNavigation ? 790 : 680, std::max(0, getWidth() - 40)),
                                                  std::min(hasNavigation ? 570 : 350, std::max(0, getHeight() - 40)));
    auto body = frame.reduced(20);
    done.setBounds(body.removeFromTop(34).removeFromRight(76));
    body.removeFromTop(20);
    auto nav = body.removeFromLeft(hasNavigation ? 150 : 0);
    for (auto *item : {&audio, &library, &session})
        if (item->isVisible()) {
            item->setBounds(nav.removeFromTop(36).withTrimmedRight(12));
            nav.removeFromTop(8);
        }
    detail = body.withTrimmedLeft(hasNavigation ? 18 : 0);
    auto fields = detail.reduced(18);
    fields.removeFromTop(34);
    folderCaption.setBounds(fields.removeFromTop(26));
    folderPath.setBounds(fields.removeFromTop(36));
    fields.removeFromTop(12);
    auto row = fields.removeFromTop(34);
    chooseFolder.setBounds(row.removeFromLeft(124));
    row.removeFromLeft(8);
    refresh.setBounds(row.removeFromLeft(85));
    row.removeFromLeft(8);
    openFolder.setBounds(row.removeFromLeft(106));
    libraryError.setBounds(fields.removeFromTop(40));
    auto sessionArea = detail.reduced(18).withTrimmedTop(36);
    for (auto *button : {&saveState, &loadState, &reset}) {
        button->setBounds(sessionArea.removeFromTop(35).withWidth(210));
        sessionArea.removeFromTop(9);
    }
    if (audioPage)
        audioPage->setBounds(detail.reduced(18).withTrimmedTop(34));
}

void SettingsPanel::paint(juce::Graphics &g) {
    g.fillAll(inset.withAlpha(.78f));
    pedal::ui::drawPanel(g, frame.toFloat(), 14.f, panel, brandDeep);
    pedal::ui::drawPanel(g, detail.toFloat(), 10.f, current == Page::Library ? librarySurface : canvas,
                        current == Page::Library ? libraryDivider : lineStrong);
    g.setColour(ink);
    g.setFont(pedal::ui::display(23.f));
    g.drawText("Settings", frame.reduced(20).withHeight(34), juce::Justification::centredLeft);
    const auto section = current == Page::Audio ? "Audio / MIDI"
                          : current == Page::Library ? "Pedal Library" : "Standalone session";
    g.setFont(pedal::ui::display(17.f));
    g.drawText(section, detail.reduced(18).withHeight(25), juce::Justification::centredLeft);
}
