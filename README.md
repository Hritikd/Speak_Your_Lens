# ByFriday · Agentic Shopping

**Three stock-outs. One deadline.** ByFriday helps eyewear shoppers find a pair they like, check the delivered price and keep control when stock changes.

Vision Hack · Track 04 · R5.1.3 · Hritik Datta

## [Open the public ByFriday demo on AWS ↗](https://ho34rnxy7uatdi5s2gwk76zbaa0qjlwa.lambda-url.us-east-1.on.aws/)

**Temporary event demo · Ends 19 December 2026 at 5:05 PM IST (11:35 UTC).** Open the link in a browser and use fictional examples only. No sign-in or installation is needed for typing or tapping. Inventory, delivery and holds are simulated.

### Try the stock-out challenge

1. Enter **A quiet look for the boardroom. I have an oval face.** Face shape guides styling. Size remains open.
2. Enter **Black round frames, wide, clear lenses, Pune by Friday, under ₹850.** Confirm the details. Orbit 37 costs ₹650 delivered.
3. Simulate stock-outs in Pune, Mumbai and Bengaluru, in order. Watch the same pair move from ₹650 to ₹799. The final stock-out stops the cart because ₹850 fails a strict under-₹850 limit.
4. Choose **Allow up to ₹850**. Compare Orbit 37 and Orbit 97. The replacement costs ₹51 more than the previous route and arrives four days earlier. Switching and approving a five-minute demo hold are separate decisions. Release the hold.

## Run locally after the event

Run `python3 -B preview.py` and open [the local preview on this computer](http://127.0.0.1:4199/). Use fictional examples only. This preview uses a recorded Bedrock ranking and recalculates each cart in Python. No AWS account, paid calls, voice setup or installs are needed for the typed path with Python 3.10+.

## What is real

The temporary AWS deployment used Lambda, DynamoDB and Bedrock Mistral Large 3 in us-east-1. The browser sends supported fictional choice codes. Eight fixed style briefs bound model use. The model ranks styles, while Python checks the exact size category, lens compatibility, discount, stock, shipping and deadline. Actual physical fit, prescription verification and payments are outside the demo. All 180 frames and all fulfillment data are fictional. Reference date 19 December 2026.

## What we measured

Run `python3 -B tests/cart_matrix.py`. Of 8,640 fictional combinations, 4,101 returned a quote that passed the tested checks and 4,539 returned no cart. A second run with one simulated stock-out per quote found 1,865 same-frame alternatives, 786 different-frame options and 1,450 cases without a valid route. These are synthetic planner results. No customer conversion lift has been measured.

## Optional Mac companion and browser voice

From this folder run `python3 -B companion.py` and open http://127.0.0.1:4201/. This binds to loopback. Typing uses Python’s standard library. On the original Mac, `/opt/miniconda3/bin/python -B companion.py` can use the existing Whisper Base checkpoint, PyTorch, macOS Rishi speech and the installed Gemma 4 model in Ollama. These are optional. No code here downloads them. The three-turn sample uses synthetic audio and no microphone. You can interrupt spoken replies, pause between turns, finish manually or cancel without sending. Keep all examples fictional.

For a public-mode rehearsal run `python3 -B preview.py` on a free port 4199. This uses the same code whitelist and planner as the candidate web package, with in-memory storage and recorded ranking outputs. On supported browsers choose **Talk to me** to check English (US) recognition on this site. This does not start the microphone or download anything. If shown, **Set up English (US)** authorizes the browser to enable or download the pack. The browser may start that download immediately. Closing the panel cannot cancel a browser-managed download. Use **Check again** if needed. Only **Start conversation** starts recognition. Grant microphone permission if prompted. A local English output voice enables spoken replies. Escape stops voice. No cloud dictation fallback is used. **Shop by tapping** focuses the choices without changing the order. A different URL may require setup again. Public requests have a limited vocabulary, so new phrases may need rewording.

The earlier Mac bridge has expired. Its retired endpoint is replaced by an inert placeholder in this GitHub copy. Use the local default.

## A one-minute demo

1. Start with “A stylish black frame with good lenses for an oval face.” Compare the early suggestions. The assistant keeps the face and frame shape separate. Ask “Compare lenses” or “My first pair”.
2. Say or type “Wide, clear lenses, Pune by Friday, under ₹650.” Try “Check it.” The strict cap excludes an exactly ₹650 pair. Choose **Allow up to ₹650** deliberately.
3. Choose a black rectangle if needed. Simulate Pune stock-out. Compare source, arrival and total. If the same frame cannot arrive, a switch needs consent. Try “Only round frames, not rectangle.” Check the pair again.
4. Approve a temporary demo hold separately, then release it. No money changes hands. Release keeps the selected frame when feasible.

## Evidence and boundaries

Run `python3 -B -m unittest discover -s tests`, `node --test tests/dialogue.test.mjs` and `python3 -B tests/cart_matrix.py`. For the optional audio probe, start a separate `companion.py --port 4203` with the original Mac Python environment. Run `node tests/audio_probe.mjs` with the working directory at this project root. It synthesizes only hard-coded fictional inputs. The times combine samples to endpoint with measured local HTTP time, excluding speaker output. The first timing column measures simulated endpoint wait, the next measures recognizer decode and the third the local request round trip.

The browser converts public requests to finite choices before transmission. AWS uses a Lambda function URL with DynamoDB conditional writes and a fixed shortlist task for Bedrock Mistral Large 3 in us-east-1. Only eight distinct server-defined briefs can consume an inference slot. The model ranks styles. Deterministic code checks fit category, lens, stock, discounts, price in paise and arrival. Spoken “check it” can start that calculation at review. It cannot reserve a pair.

The source contains the earlier infrastructure template for its window tests. Do not run the create-stack launcher to update an existing deployment. Only the Lambda runtime ZIP belongs on AWS. Review the infrastructure source before any deployment. This repository does not deploy automatically. See web/NOTICE for attribution. Organizers must decide build-from-zero eligibility.
