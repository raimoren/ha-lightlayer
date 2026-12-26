## LightLayer 1.1.0 RC3

- Scenes now have their own section for managing room favorites. (#53)
- Switches with only a single press assigned run that action once on a recognized double or long press. Explicit gesture actions keep their assignments. (#65)
- Momentary inputs that report both press and release now support a long press threshold in milliseconds. Earlier releases count as short presses. (#65)
- Press timing in Activity shows how LightLayer recognized a gesture, what it waited for, when it sent commands, requested fade durations and matching state reports from Home Assistant. (#45)
- Guided setup now starts with a choice between importing a JSON backup and configuring a first light. It explains visibility and recipe updates, offers room presets and previews a lighting profile with adjustable fade times. (#36)
