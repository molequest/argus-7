# Security Policy

## Architecture & Threat Model

Argus-7 is designed to operate strictly on a local home network without cloud services or external telemetry:

- **No Cloud Dependencies**: Voice wake-word detection (`okay_nabu`) runs locally on the ESP32-S3, and speech-to-text, intent handling, and text-to-speech run against your local Home Assistant Assist pipeline.
- **Encrypted Native API**: Communication between Argus-7 and Home Assistant uses the ESPHome Native API encrypted with a 32-byte Noise PSK stored in `firmware/secrets.yaml` (gitignored).
- **Secrets Management**: Never commit `firmware/secrets.yaml` or personal network configuration to version control. Use `firmware/secrets.yaml.example` as a template.

## Reporting a Vulnerability

If you discover a security issue in the Argus-7 firmware, Home Assistant integration scripts, or Python tooling:

1. **Do not open a public GitHub issue** for sensitive vulnerabilities that could expose user networks or credentials.
2. Contact the maintainers privately via GitHub (`@molequest`) or open a private security advisory if enabled on the repository.
3. Include a clear description of the issue, affected files, and steps to reproduce.
