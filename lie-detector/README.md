# Tell: a for-fun lie detector

A browser app inspired by the "AI lie detector" overlays on social video. Type a claim, then run it on a
**live webcam** or an **uploaded video**. Tell tracks the face (478 landmarks + blendshapes via MediaPipe
Face Landmarker) and the voice, learns a calm baseline from the first few seconds, then scores how much
these signals change while the claim is being made:

| Signal | How it is measured |
| --- | --- |
| Blink rate | eye-blink blendshape crossing 0.5 |
| Gaze shifts | sudden changes in eye-look blendshapes |
| Lip press | mouth press / roll blendshapes |
| Brow tension | brow down + inner brow raise |
| Micro-expressions | brief jumps in smile, sneer, frown, dimple |
| Head motion | nose-tip movement relative to face width |
| Voice pitch / wobble | autocorrelation pitch tracker (75–400 Hz) |
| Hesitations | pauses between bursts of speech |

The "deception probability" is a weighted, logistic-scaled sum of those changes. **It is a game score.**
Stress signals come from nerves, effort, lighting and camera quality as much as from lying, and no camera
or AI system can reliably detect lies. Don't use it to judge real people.

## Run it

Camera and microphone need a real browser page served over `http://localhost` or HTTPS:

```bash
cd lie-detector
python3 -m http.server 8000
# open http://localhost:8000
```

Everything runs locally in the browser; nothing is uploaded anywhere.

## Files

- `index.html`, `app.js`: the app
- `vendor/`: MediaPipe Tasks Vision 0.10.14 (Apache-2.0), JS bundle and WASM
- `models/face_model.js`: MediaPipe Face Landmarker model (Apache-2.0), base64-encoded
