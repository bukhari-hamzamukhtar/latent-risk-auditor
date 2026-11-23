"""
gpu/launch.py  -  run one of the GPU scripts in its OWN Python process on the Colab VM.

`colab exec -f script.py` runs the script inside the notebook kernel, so every model it loads
stays in GPU memory for the next script: running the detector test and then the tracker test
in one kernel ran the L4 out of memory and lost the VM. This cell starts the script as a
separate process, streams its output, and the memory is freed when it ends.

    colab exec -s fyp-gpu --env SCRIPT=/content/open_vocab.py -f gpu/launch.py
"""
import os
import subprocess
import sys

script = os.environ["SCRIPT"]
env = dict(os.environ, PYTHONUNBUFFERED="1", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
p = subprocess.Popen([sys.executable, "-u", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     text=True, env=env)
for line in p.stdout:
    print(line, end="", flush=True)
print("== %s exited with %d" % (os.path.basename(script), p.wait()), flush=True)
