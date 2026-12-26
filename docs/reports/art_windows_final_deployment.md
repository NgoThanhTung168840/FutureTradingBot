# Final Windows Execution Host Deployment

The single operator command is:

```powershell
Set-Location C:\Users\LENOVO\Documents\Project\BotTradingFuture
.\scripts\deploy_art_worker.ps1
```

Run it in elevated PowerShell. It verifies `LAPTOP-RTBVHMU4\art_demo_worker`
exists and is not an Administrators member, copies the Python execution host and
the required `bottrading` package to `C:\ProgramData\FutureTradingBotWorker`,
creates only a non-secret ACL fixture, applies the three ACL boundaries, runs
the effective worker probe and executes the no-order host self-test under the
worker account. It does not call Binance, read credentials, create a trading
permit, or start `bottrading.art_demo run`.

The deployment report is written to the protected runtime directory. A PASS
means only `DEPLOYMENT_PASS_NO_ORDER`; it is not Demo readiness. The remaining
operator steps are a separately provisioned independent permit and fresh signed
Demo preflight/recovery review. The script fails closed on any account, ACL,
fixture, artifact or self-test error.

The script has not been run by Codex because it requires administrative ACL
changes and a worker password. No deployment PASS is claimed here.
