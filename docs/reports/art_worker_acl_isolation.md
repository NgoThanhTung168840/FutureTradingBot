# Windows Worker ACL Isolation

The provisioning boundary is now split into three directories outside the
repository:

| Directory | Worker access | Administrative recovery |
|---|---|---|
| `FutureTradingBotWorker` | read/execute only (`RX`) | SYSTEM/Administrators full |
| `FutureTradingBotPermit` | read only (`R`) | SYSTEM/Administrators full |
| `FutureTradingBotRuntime` | modify/write (`M`) | SYSTEM/Administrators full |

The script removes only the worker account's prior grant before applying the
new least-privilege grant, so it is idempotent and does not recursively delete
files or remove administrative recovery access. It rejects the interactive
user as `ServiceAccount` and never creates a Demo permit.

Run elevated PowerShell:

```powershell
.\scripts\provision_art_worker.ps1 -ServiceAccount 'LAPTOP-RTBVHMU4\art_demo_worker'
.\scripts\verify_art_worker_acl.ps1 -RunAsWorker
```

The effective probe must report worker writes denied in WorkerRoot and
PermitRoot, and allowed in RuntimeRoot. The no-order host self-test can then be
run under the service identity against RuntimeRoot. An elevated administrator
can bypass Windows ACLs; ACLs are not a defense against full administrator
control. This task did not apply ACL changes on the operator machine and did
not access credentials, start the runner or submit orders.
