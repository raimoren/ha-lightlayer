## LightLayer 1.1.0 RC2

- LightLayer now includes a guided test panel in English and Czech. It shows which bulb will respond, the planned values and timing, and the values Home Assistant reports. (#35)
- Temporary lighting sequences leave saved settings and alarms unchanged. LightLayer can restore the original brightness and white temperature of supported bulbs, respects intervening commands and reports when restoration could not be confirmed.
- Results and notes can be exported as a local JSON file. Automatic observations omit entity IDs and room names.
- Feedback from a diagnostic run no longer clears confirmed output targets for the managed light.
