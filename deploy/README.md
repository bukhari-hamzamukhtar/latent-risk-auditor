# The team's shared copy

One copy of the web app that the whole team uses at the same time, from any browser, behind a
password. It runs on a small AWS server (EC2 t3.small, Mumbai) paid by the account's free-plan
credit. It works like the laptop copy, with one difference: inD is left out, because its licence
allows research use but not passing the data on.

What "the same time" means here: everyone sees the same sites, near misses, verdicts, audits and
what-ifs. Every open page asks the server every 8 seconds what has changed (`/api/changes`) and
redraws itself when a teammate's work changed it, unless someone is typing on that page. Verdicts
carry the name given on the password page. Audits of new footage queue and run one at a time.

## Files

| file | what it does |
|---|---|
| `make_bundle.py` | stages the code, tracks, results and detector weights (inD left out) and sends them to the private Hugging Face dataset `lra-bundle`, in resumable parts |
| `ec2_setup.sh` | runs on the server: swap, Python and libraries, the logins (root-only), the app and data, the service, Caddy for the https link |
| `ec2_deploy.py` | runs on the laptop: copies the logins and the setup script to the server and runs it; `update` pulls new code and restarts |
| `deploy_space.py`, `space/` | the same copy as a Hugging Face Space. Since 2026 a Docker Space needs a PRO account ($9 a month), so it is not used |

## Updating the shared copy

    python -E -P -X utf8 deploy/make_bundle.py                       # with HF_TOKEN (write) set: sends what changed
    python -E -X utf8 deploy/ec2_deploy.py <address> <key.pem> update  # the server pulls the code and restarts

`update` pulls code only. The results on the server hold the team's own work and are never
overwritten from the laptop.

## On the server

    sudo systemctl status lra       # the app
    sudo journalctl -u lra -n 50    # its log
    sudo systemctl restart lra
