import os


def write_simulator(proc_root, workspace, pid, uid=1000, ticks=900):
    process_dir = os.path.join(proc_root, str(pid))
    if not os.path.isdir(process_dir):
        os.makedirs(process_dir)
    with open(os.path.join(process_dir, "comm"), "w") as stream:
        stream.write("hpeesofsim\n")
    with open(os.path.join(process_dir, "status"), "w") as stream:
        stream.write("Name:\thpeesofsim\nUid:\t{0}\t{0}\t{0}\t{0}\n".format(uid))
    with open(os.path.join(process_dir, "cmdline"), "wb") as stream:
        stream.write(b"hpeesofsim\0-input\0netlist.log\0")
    suffix = ["S"] + ["0"] * 18 + [str(ticks)]
    with open(os.path.join(process_dir, "stat"), "w") as stream:
        stream.write("{0} (hpeesofsim) {1}\n".format(pid, " ".join(suffix)))
    with open(os.path.join(process_dir, "cwd"), "w") as stream:
        stream.write(workspace)
    return process_dir
