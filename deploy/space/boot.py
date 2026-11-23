"""
boot.py  -  starts the team's shared copy of the Latent Risk Auditor on its Hugging Face Space.

1. the app (code, tracks and results, inD left out) from the private dataset BUNDLE_REPO
2. the team's saved work (verdicts, audits, what-ifs, cameras) from STATE_REPO, on top of it
3. the Colab login the GPU detector uses, when the COLAB_TOKEN secret is set
4. the server in team mode, behind the password APP_PASSWORD

Secrets of the Space: HF_TOKEN (write), APP_PASSWORD, COLAB_TOKEN, KAGGLE_API_TOKEN.
Variables: BUNDLE_REPO, STATE_REPO. See deploy/README.md in the project.
"""
import os
import sys
import time

from huggingface_hub import snapshot_download

APP = os.path.join(os.environ.get("HOME", "/home/user"), "fyp")
t = time.time()
snapshot_download(os.environ["BUNDLE_REPO"], repo_type="dataset", token=os.environ["HF_TOKEN"], local_dir=APP)
print("boot: the app and its data are ready (%.0f s)" % (time.time() - t), flush=True)

sys.path.insert(0, os.path.join(APP, "webapp"))
import persist  # noqa: E402

print("boot: %d files of the team's work put back" % persist.restore(), flush=True)

if os.environ.get("COLAB_TOKEN"):
    import keyring
    keyring.set_password("google-colab-cli", "oauth_token", os.environ["COLAB_TOKEN"])
    print("boot: the Colab login is in place for the GPU detector", flush=True)

os.chdir(APP)
os.execvp(sys.executable, [sys.executable, "-X", "utf8", os.path.join(APP, "webapp", "server.py"), "--team",
                           "--host", "0.0.0.0", "--port", os.environ.get("PORT", "7860"), "--no-browser", "--no-build"])
