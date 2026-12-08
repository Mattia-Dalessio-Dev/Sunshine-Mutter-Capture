# Sunshine-Mutter-Capture

Experimental research into native GNOME Mutter capture support
for Sunshine.

This is an unofficial, AI-assisted research project.
It is not affiliated with LizardByte or GNOME.

## Motivation

Investigate an alternative GNOME-specific capture backend for
virtual displays while retaining Sunshine's existing encoding
infrastructure.

## Upstream compatibility

- Sunshine: v2026.914.233613
- Revision: 63d35f702ee9e362e43263742981836ec0710384
- Tested compositor: Mutter 50.1
- Session: GNOME Wayland
- Distribution: Ubuntu 26.04.1 LTS

## Experimental validation

On December 8, 2026, a local, explicitly authorized test on
an HP EliteBook 840 G3 successfully negotiated:

- A temporary 1280x720 virtual monitor.
- Native Mutter ScreenCast capture.
- PipeWire DMA-BUF buffers.
- Variable-rate capture.
- Intel VAAPI H.264 encoder validation.
- Successful encoder probe exit status 0.
- Successful temporary capture session cleanup.

The test was performed with Mutter Guard installed.
The existing display topology was preserved after cleanup.

## Limitations

This is an encoder-validation prototype, not a finished
streaming backend.

- Full Moonlight streaming remains unverified.
- Resolution handling is currently experimental and fixed.
- Independent per-display input is not implemented here.
- AMD and NVIDIA hardware require validation.
- HDR and other encoding formats require validation.
- Session lifecycle and recovery require further testing.

Capture must remain explicitly authorized by the local user.
The prototype is not intended to circumvent session permissions.

## Repository structure

- patches/: historical and tested source modifications.
- tools/: experimental integration and validation utilities.

The patches represent different development snapshots.
Do not apply them cumulatively without reviewing their contents.

The tested-local-source.patch records the local source
modifications present at publication preparation.

## Related projects

- Sunshine: https://github.com/LizardByte/Sunshine
- Mutter Guard: https://github.com/Mattia-Dalessio-Dev/Mutter-Guard

## License

See LICENSE and NOTICE.

Original upstream copyright and licensing notices remain
applicable to derivative code.
