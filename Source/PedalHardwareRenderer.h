#pragma once
#include <juce_gui_basics/juce_gui_basics.h>
#include <vector>

// Geometry is in the pack's unskewed face space. Callers share that transform
// with controls; these painters never depend on pack names or audio parameters.
namespace pedal::hardware {
juce::Image makeFinishTexture(int width, int height, int style, float amount, int seed);
juce::Image makeWoodTexture();
// "cast" lids only. Real enamel is never a perfect vector fill: broad, faint
// mottling in film thickness and a fine orange-peel relief lit by the shared key
// light. Same 2x face density and caching as makeFinishTexture.
juce::Image makePaintRelief(int width, int height, int seed);
// "cast" lids only. Silkscreen ink is a thin porous film: mesh pinholes and uneven
// coverage let the paint show through, and the ink edge has a hair of relief (lit
// upper left, shadowed lower right). Built from the artwork at 3x face density;
// grey metal and soft shadows in the artwork are left alone. cacheKey 0 = no cache.
juce::Image makeInkWear(const juce::Drawable &artwork, int width, int height, juce::Colour paintTop,
                        juce::Colour paintBottom, int seed, juce::int64 cacheKey);
void drawWoodenStage(juce::Graphics &, juce::Rectangle<float>, const juce::Image &);
void drawSkirtedKnob(juce::Graphics &, juce::Rectangle<float>, float angle, juce::Colour cap,
                     juce::Colour skirt, juce::Colour pointer, bool planView = false);
void drawRubberTreadle(juce::Graphics &, juce::Rectangle<float>, bool planView = false);
void drawPanelStep(juce::Graphics &, juce::Rectangle<float>, float position, juce::Colour paint, bool planView = false);
void drawFoldedRims(juce::Graphics &, juce::Rectangle<float>, juce::Colour top, juce::Colour bottom);
void drawKnurledKnob(juce::Graphics &, juce::Rectangle<float>, float angle, juce::Colour cap,
                     juce::Colour skirt, juce::Colour pointer, bool planView = false, bool fluted = false);
// planView: strict top-down ("cast" edge). No side of the nut is visible and every
// shadow follows the shared upper-left key light.
void drawMetalFootswitch(juce::Graphics &, juce::Rectangle<float>, bool brass, bool planView = false);
void drawSmoothKnob(juce::Graphics &, juce::Rectangle<float>, float angle, juce::Colour cap,
                    juce::Colour skirt, juce::Colour pointer, bool planView = false);
void drawAcrylicKnob(juce::Graphics &, juce::Rectangle<float>, float angle, juce::Colour cap,
                     juce::Colour skirt, juce::Colour pointer, bool planView = false);
// Moulded cap with a fluted grip and a domed top; flutes turn with the shaft,
// lighting stays in panel space.
void drawScallopedKnob(juce::Graphics &, juce::Rectangle<float>, float angle, juce::Colour cap,
                       juce::Colour skirt, juce::Colour pointer);
// Plan view of a 1/4" jack nut and sleeve leaving a side wall. `housing` is the
// protruding part in face space; the body edge is on the left unless rightSide.
// castLength > 0 (face units) casts its shadow along the shared key light ("cast"
// edge); 0 keeps the legacy short drop shadow.
void drawSideJack(juce::Graphics &, juce::Rectangle<float> housing, bool rightSide, bool brass,
                  float castLength = 0.f);
// Single key light for strict plan view ("cast" edge): it comes from the upper
// left and above, so every cast shadow falls down and to the right.
inline constexpr float shadowDirX = .42f, shadowDirY = .91f;
// Shadow of a part standing `lengthPx` proud of the floor (screen space): broad
// ambient occlusion, a key-light shadow along the shared direction, and a tight
// contact line where the part meets the floor.
void drawCastShadow(juce::Graphics &, const juce::Path &silhouette, float lengthPx);
// Plan view of a die-cast lid: flat painted top plus a filleted rim `fillet`
// wide. `outline` is closed, in face space; each rim facet is lit by the key light
// from its own normal, so top and left rims read bright, bottom and right dark.
void drawCastTop(juce::Graphics &, const std::vector<juce::Point<float>> &outline, float fillet,
                 juce::Colour top, juce::Colour bottom, juce::Rectangle<float> face);
enum class TogglePosition { Up, Centre, Down };
void drawToggleSwitch(juce::Graphics &, juce::Rectangle<float>, TogglePosition, bool planView = false);
void drawPushButton(juce::Graphics &, juce::Rectangle<float>, bool active, bool planView = false);
void drawLinearFader(juce::Graphics &, juce::Rectangle<float> bounds, float normalizedValue, bool vertical,
                     juce::Colour cap, juce::Colour skirt, juce::Colour pointer, bool planView = false);
} // namespace pedal::hardware
