#pragma once

#include "UITheme.h"
#include <juce_audio_utils/juce_audio_utils.h>

class SettingsPanel final : public juce::Component {
  public:
    struct Standalone {
        juce::AudioDeviceManager *devices = nullptr;
        juce::Value *muteInput = nullptr;
        int inputs = 0, outputs = 0;
        bool midiOutput = false;
        std::function<void()> minimise, close, saveState, loadState, reset;
    };

    explicit SettingsPanel(const Standalone &);
    ~SettingsPanel() override;
    void setLibraryFolder(const juce::File &, const juce::String &error);
    void paint(juce::Graphics &) override;
    void resized() override;
    void mouseDown(const juce::MouseEvent &) override;

    std::function<void()> onDismiss;
    juce::TextButton chooseFolder{"Choose folder..."}, refresh{"Refresh"}, openFolder{"Open folder"};

  private:
    enum class Page { Audio, Library, Session };
    class AudioPage;
    Standalone standalone;
    std::unique_ptr<AudioPage> audioPage;
    Page current = Page::Library;
    juce::Rectangle<int> frame, detail;
    juce::TextButton audio{"Audio"}, library{"Library"}, session{"Session"}, done{"Done"};
    juce::Label folderCaption, libraryError;
    juce::TextEditor folderPath;
    juce::TextButton saveState{"Save current state..."}, loadState{"Load a saved state..."},
        reset{"Reset to default state"};

    void showPage(Page);
};
