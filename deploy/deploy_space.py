"""
deploy/deploy_space.py  -  create or update the team's Hugging Face Space, its secrets, and restart it.

    HF_TOKEN=... APP_PASSWORD=... python -E -X utf8 deploy/deploy_space.py         # create or update, then restart
    HF_TOKEN=... python -E -X utf8 deploy/deploy_space.py restart                  # only restart (new bundle)
    HF_TOKEN=... python -E -X utf8 deploy/deploy_space.py status

Secrets it sets (never written to a file): HF_TOKEN (write; reads the private bundle and saves the
team's work), APP_PASSWORD, COLAB_TOKEN (this laptop's Colab login, for the GPU detector) and
KAGGLE_API_TOKEN (the Kaggle account, the GPU fallback). Variables: BUNDLE_REPO, STATE_REPO.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPACE = os.environ.get("SPACE_REPO", "bukhari-hamzamukhtar/latent-risk-auditor")
BUNDLE = os.environ.get("BUNDLE_REPO", "bukhari-hamzamukhtar/lra-bundle")
STATE = os.environ.get("STATE_REPO", "bukhari-hamzamukhtar/lra-state")


def colab_token():
    try:
        import keyring
        return keyring.get_password("google-colab-cli", "oauth_token") or ""
    except Exception:                                  # noqa: BLE001
        return ""


def kaggle_token():
    if os.environ.get("KAGGLE_API_TOKEN"):
        return os.environ["KAGGLE_API_TOKEN"]
    p = os.path.expanduser("~/.kaggle/access_token")
    return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else ""


def main():
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ["HF_TOKEN"])
    what = sys.argv[1] if len(sys.argv) > 1 else "deploy"
    if what == "status":
        rt = api.get_space_runtime(SPACE)
        print("stage:", rt.stage, "| hardware:", rt.hardware)
        return
    if what == "deploy":
        api.create_repo(SPACE, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
        secrets = {"HF_TOKEN": os.environ["HF_TOKEN"], "APP_PASSWORD": os.environ.get("APP_PASSWORD", ""),
                   "COLAB_TOKEN": colab_token(), "KAGGLE_API_TOKEN": kaggle_token()}
        for k, v in secrets.items():
            if v:
                api.add_space_secret(SPACE, k, v)
            print("secret %-16s %s" % (k, "set" if v else "MISSING"))
        for k, v in {"BUNDLE_REPO": BUNDLE, "STATE_REPO": STATE}.items():
            api.add_space_variable(SPACE, k, v)
        api.upload_folder(repo_id=SPACE, repo_type="space", folder_path=os.path.join(HERE, "space"),
                          commit_message="the team's shared copy: image and start-up")
        print("Space files uploaded")
    api.restart_space(SPACE)
    print("restarting: https://huggingface.co/spaces/%s" % SPACE)
    print("the app itself: https://%s.hf.space" % SPACE.replace("/", "-").replace("_", "-").lower())


if __name__ == "__main__":
    main()
