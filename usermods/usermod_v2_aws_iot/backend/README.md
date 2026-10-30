# AWS backend for the AWS IoT usermod

Server-side pieces that go with the usermod in the parent folder. They are not
part of the firmware; they are kept here so the backend is versioned together
with the device protocol it implements. All code in this folder is
AI-generated and was tested by hand against a real AWS account, not by an
automated test suite.

Nothing here may contain account IDs, endpoints, certificates or keys. The
policy files use `REGION`, `ACCOUNT_ID` and `USER_POOL_ID` placeholders.

## How it fits together

```text
Android app --(Cognito sign-in, JWT)--> API Gateway (HTTP API, JWT authorizer)
                                           |
                                  Lambda: claim_device / devices
                                           |
        DynamoDB: Devices, Access, ShareCodes      AWS IoT Shadow  <--MQTT/TLS-->  light
```

- A light registers itself (fleet provisioning by claim) and gets its own
  certificate. See `aws_iot_provisioner.h` in the parent folder.
- A customer takes ownership by sending a one-time pairing code to the light
  over the local network and then calling the claim endpoint with the same code.
  The light reports the code in its Shadow; `claim_device.py` compares it.
- Customers never get AWS IoT permissions. The app calls the API, and the
  Lambda checks the customer's access before changing the light's Shadow.

## Contents

| Path | Purpose |
|---|---|
| `lambda/pre_provision.py` | Pre-provisioning hook: only accepts a 12-digit uppercase hex ID that is not already registered |
| `lambda/claim_device.py` | `POST /devices/claim`: verifies the pairing code, atomically records the owner, tells the light it is claimed |
| `lambda/devices.py` | List devices, read and set state, share codes, join, list members, remove member, leave |
| `aws/iot_policy_device.json` | Policy for each light's own certificate (its own Shadow topics only) |
| `aws/iot_policy_claim.json` | Policy for the shared claim certificate (can only run the provisioning template) |
| `aws/provisioning_template.json` | Provisioning template body (`PeakLights-Template`) |
| `aws/lambda_policy_*.json` | Inline permission policies for each Lambda's execution role |
| `tools/claim_register_test.py` | Simulates a light registering with the claim certificate |
| `tools/cognito_signin_test.py` | Signs in to Cognito and optionally calls the API with the token |
| `tests/offline_lifecycle_test.py` | Offline test of the ownership rules (no AWS needed) |

## AWS resources (names used by the code)

- IoT policies `PeakLights-DevicePolicy`, `PeakLights-ClaimPolicy`, and an
  active claim certificate with only the claim policy attached.
- Provisioning template `PeakLights-Template` (claim certificate type), with
  `PeakLights-PreProvision` as its pre-provisioning hook.
- DynamoDB tables `PeakLights-Devices` (key `deviceId`), `PeakLights-Access`
  (keys `userId`, `deviceId`; index `byDevice` on `deviceId`, `userId`) and
  `PeakLights-ShareCodes` (key `codeHash`, TTL attribute `expiresAt`).
- Cognito user pool with email sign-in and a public app client (no secret).
- Lambdas `PeakLights-PreProvision`, `PeakLights-ClaimDevice` and
  `PeakLights-Devices` (the latter needs the `USER_POOL_ID` environment
  variable), behind an HTTP API with a JWT authorizer on every route.

## API routes (all require a signed-in user)

| Route | Who | Result |
|---|---|---|
| `POST /devices/claim` | anyone with the light's pairing code | owner |
| `GET /devices` | signed-in user | the user's devices |
| `GET /devices/{id}/state` | owner or member | reported state |
| `POST /devices/{id}/state` | owner or member | sets desired state (`on`, `bri`, `col`, `effect`, validated) |
| `POST /devices/{id}/share` | owner or member | one-time share code (15 minutes) |
| `POST /devices/join` | anyone with a share code | member |
| `GET /devices/{id}/members` | owner | members with emails |
| `DELETE /devices/{id}/members/{userId}` | owner | removes a member (never the owner) |
| `POST /devices/{id}/leave` | member | leaves |
| `POST /devices/{id}/unclaim` | owner | hands the light over: removes the owner and all members, tells the light to accept a new owner |

A signed-in user without access to a device always gets `404`, the same as for
a device that does not exist.

## Ownership epochs

Every claim stamps a unique value (`claimedAt` on the device record, `epoch` on
the owner's access row). Access rows and share codes only count while their
epoch matches the device's current one. After an unclaim and a new claim,
anything left from the previous owner (for example a row the cleanup missed,
because the members index is eventually consistent) is inert, and a share code
made by the previous owner is rejected. The unclaim itself deletes the device
record and the access rows in one transaction.

Unclaiming does not delete the light's certificate or Thing: a light's cloud
identity belongs to the hardware, only ownership changes. A full credential
wipe (a compromised key) is an administrator task: delete the Thing and its
certificate in AWS and erase the light's NVS.

Access rows written before epochs existed have no epoch and are treated as
stale; claim such a light again (delete its rows in the `PeakLights-Devices`
and `PeakLights-Access` tables first).

## Tests

`python3 tests/offline_lifecycle_test.py` exercises the ownership rules against
an in-memory stand-in for DynamoDB. It does not evaluate real DynamoDB
expressions, so the conditions in the Lambdas are only verified by hand against
AWS.

## Security notes

- Share codes are stored only as SHA-256 hashes, expire after 15 minutes and
  can be used once.
- Passwords are never handled by this code. `cognito_signin_test.py` needs the
  app client to allow `ALLOW_USER_PASSWORD_AUTH`; enable that only while
  testing and use SRP in the real app.
- The device's local JSON API is unauthenticated (as all of WLED is). Anyone on
  the same network can send a pairing code to an unclaimed light and claim it
  first. The claimed flag closes that window afterwards.

## Not done yet

- Throttling on the API and a lockout after repeated wrong pairing codes.
- A reset path for a light that cannot reach the cloud (unclaim needs the
  backend; WLED's own button and web factory reset do not clear the cloud
  identity or the claimed flag).
- The AWS free account plan expires after six months or when credits run out;
  a paid plan is needed before real customers.
