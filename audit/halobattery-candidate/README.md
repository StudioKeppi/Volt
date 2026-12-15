# HaloBattery candidate subset (source review only)

Four original modules from https://github.com/HeyOkay/HaloBattery/tree/3c2a07260ee0946879dbf4851939506ee20ef72f, with the original MIT license. The original broad package initializer is replaced with an import-free initializer. This keeps the existing Logitech G903 and JBL Quantum 910 integration interfaces; Flip 7 uses separate code. No original provider implementation is changed. The historical installer already selected four modules; this review makes that boundary explicit in versioned source. No executable, installer, download-at-runtime mechanism or registry changes are included. Not approved for installation or distribution. Windows hardware and upstream binary verification remain pending.

The VOLT 0.7.5 panel is not modified by this commit; this is a review candidate for later integration. The unresolved Microsoft Defender incident remains a release blocker.
