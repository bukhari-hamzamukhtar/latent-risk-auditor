"""
deploy/ec2_deploy.py  -  set up (or update) the team's shared copy on the AWS server, from this laptop.

    APP_PASSWORD=... HF_READ_TOKEN=... python -E -X utf8 deploy/ec2_deploy.py <server address> <key.pem>
    python -E -X utf8 deploy/ec2_deploy.py <server address> <key.pem> update     # new code or results

setup: the logins go to the server in a private folder, deploy/ec2_setup.sh installs everything, pulls
the app and data from the private Hugging Face store, starts the service and prints the link. The logins
are written to a temporary folder here only for the copy and deleted right after.
update: after `deploy/make_bundle.py` has sent new files, the server pulls them and restarts the app.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLE = os.environ.get("BUNDLE_REPO", "bukhari-hamzamukhtar/lra-bundle")


def ssh_args(host, key):
    return ["-i", key, "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30", "ubuntu@" + host]


def run(cmd, **kw):
    print("$", " ".join(c if "token" not in c.lower() else "..." for c in cmd[:6]), "...", flush=True)
    return subprocess.run(cmd, check=True, **kw)


def setup(host, key):
    sys.path.insert(0, HERE)
    import deploy_space as D                          # reads the Colab login and the Kaggle token on this laptop
    tmp = tempfile.mkdtemp(prefix="lra_secrets_")
    try:
        env = {"APP_PASSWORD": os.environ["APP_PASSWORD"], "HF_TOKEN": os.environ["HF_READ_TOKEN"],
               "HF_WRITE_TOKEN": os.environ.get("HF_WRITE_TOKEN", ""),
               "STATE_REPO": os.environ.get("STATE_REPO", "bukhari-hamzamukhtar/lra-state"),
               "KAGGLE_API_TOKEN": D.kaggle_token(), "KAGGLE_USER": "bukharihamzamukhtar", "TEAM_MODE": "1"}
        open(os.path.join(tmp, "lra.env"), "w", newline="\n").write("".join("%s=%s\n" % kv for kv in env.items() if kv[1]))
        open(os.path.join(tmp, "colab_token.json"), "w", newline="\n").write(D.colab_token())
        shutil.copy(os.path.join(HERE, "ec2_setup.sh"), os.path.join(tmp, "ec2_setup.sh"))
        run(["ssh", *ssh_args(host, key), "mkdir -p ~/.lra_secrets && chmod 700 ~/.lra_secrets"])
        run(["scp", "-i", key, "-o", "StrictHostKeyChecking=accept-new", os.path.join(tmp, "lra.env"),
             os.path.join(tmp, "colab_token.json"), os.path.join(tmp, "ec2_setup.sh"), "ubuntu@%s:.lra_secrets/" % host])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)        # the logins never stay on this laptop in a second place
    run(["ssh", *ssh_args(host, key), "sed -i 's/\\r$//' ~/.lra_secrets/ec2_setup.sh && mv ~/.lra_secrets/ec2_setup.sh ~/ec2_setup.sh "
         "&& BUNDLE_REPO=%s bash ~/ec2_setup.sh" % BUNDLE])


def update(host, key):
    """Code only (src, webapp, gpu, deploy): the results on the server hold the team's own work (verdicts,
    audits, what-ifs) and must never be overwritten by the laptop's copy."""
    script = ("set -e; HF_TOKEN=$(sudo sed -n 's/^HF_TOKEN=//p' /etc/lra.env) ~/venv/bin/python -c "
              "\"import os; from huggingface_hub import snapshot_download as s; s('%s', repo_type='dataset', "
              "token=os.environ['HF_TOKEN'], local_dir='/home/ubuntu/fyp', "
              "allow_patterns=['src/**', 'webapp/**', 'gpu/**', 'deploy/**', 'requirements.txt', 'README.md']); print('code pulled')\" "
              "&& sudo systemctl restart lra.service && echo restarted" % BUNDLE)
    run(["ssh", *ssh_args(host, key), script])


if __name__ == "__main__":
    host, key = sys.argv[1], sys.argv[2]
    (update if len(sys.argv) > 3 and sys.argv[3] == "update" else setup)(host, key)
