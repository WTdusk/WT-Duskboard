#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum {
    PEDAL_NATIVE_ABI_V1 = 1,
    PEDAL_NATIVE_ABI_V2 = 2,
    PEDAL_NATIVE_MAX_CONTROLS = 32
};

enum {
    PEDAL_DISPLAY_NONE = 0,
    PEDAL_DISPLAY_TEXT = 1,  /* Generic OLED character screen */
    PEDAL_DISPLAY_METER = 2, /* GR / VU / Level meter */
    PEDAL_DISPLAY_TUNER = 3  /* Chromatic tuner (note + cents + reference Hz) */
};

enum {
    PEDAL_DISPLAY_FLAG_VALID = 1u << 0,   /* Signal / measurement is active */
    PEDAL_DISPLAY_FLAG_MUTED = 1u << 1,   /* Output is muted (e.g. tuner mute) */
    PEDAL_DISPLAY_FLAG_IN_TUNE = 1u << 2  /* Tuner is within in-tune tolerance */
};

typedef struct PedalHostContext {
    uint32_t size;        /* sizeof(PedalHostContext) */
    double bpm;           /* Host tempo in BPM (> 0, 120.0 fallback) */
    int32_t time_sig_num; /* Time signature numerator (e.g. 4) */
    int32_t time_sig_den; /* Time signature denominator (e.g. 4) */
    uint32_t is_playing;  /* 1 if host transport is playing, 0 otherwise */
    uint32_t is_recording;/* 1 if host transport is recording, 0 otherwise */
    double ppq_position;  /* Musical position in quarter notes */
    double bar_start_ppq; /* Start of current bar in quarter notes */
} PedalHostContext;

typedef struct PedalDisplayState {
    uint32_t size;         /* sizeof(PedalDisplayState) */
    uint32_t mode;         /* PEDAL_DISPLAY_* */
    uint32_t flags;        /* PEDAL_DISPLAY_FLAG_* */
    float value_primary;   /* Meter: normalized 0..1 or dB; Tuner: cents (-50..+50) */
    float value_secondary; /* Meter: peak/GR; Tuner: detected frequency in Hz */
    float reference_hz;    /* Tuner: A4 reference Hz (e.g. 440.0) */
    int32_t midi_note;     /* Tuner: MIDI note number (< 0 if none) */
    char text[32];         /* Null-terminated primary text (e.g. "A4", "-3.2 dB") */
    char subtext[32];      /* Null-terminated secondary text (e.g. "440.0 Hz", "GR") */
} PedalDisplayState;

typedef struct PedalNativeApiV1 {
    uint32_t abi_version;
    uint32_t control_count;
    const char *const *control_roles;
    double tail_seconds;
    void *(*create)(double sample_rate, uint32_t max_frames);
    void (*destroy)(void *instance);
    void (*process)(void *instance, const float *const *inputs, float *const *outputs,
                    uint32_t frames, const float *normalized_controls, uint32_t enabled);
} PedalNativeApiV1;

typedef struct PedalNativeApiV2 {
    uint32_t abi_version;
    uint32_t control_count;
    const char *const *control_roles;
    double tail_seconds;
    void *(*create)(double sample_rate, uint32_t max_frames);
    void (*destroy)(void *instance);
    void (*process)(void *instance, const float *const *inputs, float *const *outputs,
                    uint32_t frames, const float *normalized_controls, uint32_t enabled);
    void (*process_v2)(void *instance, const float *const *inputs, float *const *outputs,
                       uint32_t frames, const float *normalized_controls, uint32_t enabled,
                       const PedalHostContext *host_context);
    uint32_t (*read_display)(void *instance, PedalDisplayState *out_state);
} PedalNativeApiV2;

/* Module exports pedal_native_get_api. All callbacks must contain C++ exceptions.
 * The host prepares instances off the audio thread. Processing is stereo planar,
 * real-time safe, and must return dry plus any continuing trails when disabled.
 * Modules supporting ABI v2 return PedalNativeApiV2* when requested_abi >= 2,
 * and may still return PedalNativeApiV1* when requested_abi == 1. */
typedef const PedalNativeApiV1 *(*PedalNativeGetApi)(uint32_t requested_abi);

/* Optional export: pedal_native_latency_48k. Return a fixed latency at the
 * host's internal 48 kHz rate (0..2048 samples). Both active and disabled
 * processing must incur the same delay. Called during module preparation. */
typedef uint32_t (*PedalNativeLatency48k)(void);

#ifdef __cplusplus
}
#endif
