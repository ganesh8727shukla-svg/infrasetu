# Department data and pilot

## What is connected

InfraSetu can import department supplied CSV files, retain their source and
version, and show records in the Department data page. Obtain permission to
use each dataset from its owner before importing it. The source name is an
operator supplied label and does not establish official approval.

The existing NIC road layer is a reference map. It does not establish which
department owns or maintains a road. Maharashtra PWD publishes road and
bridge project lists at https://pwd.maharashtra.gov.in/en/document-category/road-bridges/
Contact the relevant PWD division for its asset register, identifiers and
permission to use the data. Ask for GIS geometry and a matching asset code.

NRSC provides access to satellite products through
https://bhoonidhi.nrsc.gov.in/ . See https://www.nrsc.gov.in/nrscnew/Data_Products_users.php?lang_code=en
for access and https://bhoonidhi.nrsc.gov.in/bhoonidhi/htmls/FAQ2.html for
ordering information. Request the product, usage rights and an imagery link
from the provider. Imported observations can link to provider imagery.
Automatic imagery acquisition and change detection require a provider
agreement and a separate integration.

For licences, request the current contractor register from the authority
that issued the registration. Include the organisation, number, status and
expiry date. Registry matches in the dashboard are based on the latest
imported file. An officer still records the licence decision.

## Import files

Use UTF-8 CSV with a header. Run from the backend folder with the project
Python environment active and the database migrated. Preview is the default.
Use a source name that includes the authority and dataset version.

```bash
python -m scripts.import_partner_data asset assets.csv --source "PWD Pune 2026-12"
python -m scripts.import_partner_data asset assets.csv --source "PWD Pune 2026-12" --apply
```

Supported file headers:

| Kind | Required columns | Optional columns |
| --- | --- | --- |
| asset | external_id, asset_code, name, type, latitude, longitude, district | location, length_km |
| observation | external_id, asset_id, observed_on, label, note | imagery_url |
| license | external_id, license_number, organisation, valid_until, status | |
| field | external_id, complaint_id, defect_present, observed_on, inspector | |

Use ISO dates such as 2026-12-01. Asset types are Road, Highway, Bridge,
Flyover, Tunnel and Culvert. Licence status is ACTIVE, SUSPENDED or EXPIRED.
Field labels are true or false. Observation and field records refer to the
existing InfraSetu asset and complaint IDs. An imagery link must be HTTPS.

Replace `asset` with `observation`, `license` or `field` for the other
files. A repeated source and external ID updates the imported record. An
asset code already owned by another record is rejected. A failed import
rolls back the whole file. Version a source consistently when updating it.

## Field validation

Have an independent inspector label whether a defect is present for each
sampled complaint. Import those labels using the field file. The dashboard
compares the recorded label with whether the stored AI detections include
a confidence of at least 20 percent. It reports the confusion matrix,
accuracy, precision and recall. Samples without an image or completed AI
analysis are excluded. Each complaint is counted once using its latest
imported label. Record sampling method, issue types, model version and
inspection dates separately during the pilot. These metrics measure defect
presence and do not establish repair quality or calibrated risk.

## Finance handoff

After an officer approves the work and checks quantities, materials and
any required inspection, the order appears in the finance queue. Record
the finance team's reference and acknowledgement or return reason in
Department data. A return places readiness on hold. This records the
handoff and audit event. A finance system API and actual payment processing
require the department's finance specification and access.

## District pilot

The dashboard shows asset and work order counts by district, completed
orders and average repair duration where timestamps exist. It also shows
median and p95 response times for the last 1,000 requests per selected
route in each running server process. Measurements reset on restart and
do not establish district scale capacity. During a pilot, record the
deployment size, concurrent users, request volume, response times,
failures and operating costs over a representative period.
