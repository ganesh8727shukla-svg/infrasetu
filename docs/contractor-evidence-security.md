# Contractor evidence and payment controls

## Controls implemented in the web application

- A contractor must submit a registration or licence number. New registrations start **Under review**. An authorised officer records the number checked, decision and review note. Only **Active** contractors with a stored number can receive or start work.
- The backend marks 15% of newly created work orders for a random independent site inspection. **Critical** and **High** priority orders are always sampled. An officer records a pass or fail note; a failed visit keeps the order in exception review and payment on hold.
- Each work order has an officer-entered planned quantity, unit and material specification. Contractors report actual quantities and materials with the after photo. Officers must record separate quantity and material checks against the scope and relevant measurement/receipt records before repair verification can close.
- Successful officer verification changes payment readiness to **Ready for finance review**. It does not transfer funds. A finance officer still needs to follow the agency's payment process.
- The existing image SHA-256 records the bytes received by the server, and exact reuse checks can identify a repeated file. Neither proves a photo was unedited before capture. Browser GPS is also a supporting signal and can be spoofed.

## Forensic image model

No dedicated image-forensics model or trained weights are present in this repository. The existing YOLO model is for road-defect detection, not image manipulation forensics. The admin page therefore says forensic screening is **not configured** and does not treat defect detection or a hash as a tamper verdict.

To add this safely, deploy and evaluate a dedicated model behind a versioned server-side inference adapter. Store the model version, input hash, integrity score, localization map, reliability/uncertainty and inference timestamp with each result. Route suspicious or low-confidence results to an officer; never use a model score as conclusive proof. Validate false-positive and false-negative rates on representative road-repair imagery before making it a gate. Do not send citizen or contractor images to an external service without agency approval and privacy review.

## Stronger capture provenance

Browser camera and geolocation APIs do not provide trusted device attestation. A production native client needs an app identity, server-issued one-time challenges, replay protection and server validation for each platform's signed assertion. Apple App Attest and Android Play Integrity both require platform-specific app and server setup. The web app currently has no native attestation client or verification keys, so it makes no attestation claim.

## Operational procedure

1. Verify the contractor registration against the relevant issuing authority before changing the status to Active. The number typed by the contractor is not itself proof of a valid licence.
2. For sampled work, send an officer who is independent of the contractor and work order author. Record site, time, measurements, materials and discrepancies in the inspection note.
3. Compare completed quantity to the approved work-order scope/measurement record and compare material grade and usage to invoices or delivery records. Keep payment on hold when a check is missing, inconsistent or failed.
4. Maintain the audit trail and require a separate finance review. This app marks readiness; it does not initiate or release payment.
