"""
gpu/colab_release.py  -  release EVERY Colab VM this account holds, including orphans.

`colab stop` only releases sessions the CLI still has in its local state. When a run is killed
mid-way the VM can stay assigned with no local record (`colab sessions` lists it as [?]) and it
keeps billing compute units: that is how about 30 units went in November. This asks the server
for every assignment and releases each one.

    C:/Python314/python.exe gpu/colab_release.py
"""
from colab_cli.common import state

before = state.client.list_assignments()
for a in before:
    print("releasing", a.endpoint)
    state.client.unassign(a.endpoint)
after = state.client.list_assignments()
print("assignments before: %d, after: %d" % (len(before), len(after)))
