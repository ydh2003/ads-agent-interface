import os


def create_ads_process(proc_root, asset_root, pid=32046, uid=1000, ticks=777):
    process_dir = os.path.join(proc_root, str(pid))
    if not os.path.isdir(process_dir):
        os.makedirs(process_dir)

    workspace = os.path.join(asset_root, "workspace")
    loader_a = os.path.join(asset_root, "loader-a")
    loader_b = os.path.join(asset_root, "loader-b")
    for path in (workspace, loader_a, loader_b):
        if not os.path.isdir(path):
            os.makedirs(path)
    library = os.path.join(loader_a, "libgemx_nvt.so")
    with open(library, "wb") as stream:
        stream.write(b"synthetic-gemx-library")

    with open(os.path.join(process_dir, "comm"), "w") as stream:
        stream.write("hpeesofde\n")
    with open(os.path.join(process_dir, "status"), "w") as stream:
        stream.write("Name:\thpeesofde\nUid:\t{0}\t{0}\t{0}\t{0}\n".format(uid))
    with open(os.path.join(process_dir, "cmdline"), "wb") as stream:
        stream.write(b"hpeesofde\0-portmapper\0" b"41782\0")
    suffix = ["S"] + ["0"] * 18 + [str(ticks)]
    with open(os.path.join(process_dir, "stat"), "w") as stream:
        stream.write("{0} (hpeesofde) {1}\n".format(pid, " ".join(suffix)))
    with open(os.path.join(process_dir, "cwd"), "w") as stream:
        stream.write(workspace)
    with open(os.path.join(process_dir, "maps"), "w") as stream:
        stream.write(
            "1000-2000 r-xp 00000000 00:00 0 {0}\n".format(library)
        )
    loader_path = os.pathsep.join((loader_a, loader_b, loader_a))
    with open(os.path.join(process_dir, "environ"), "wb") as stream:
        stream.write(
            ("LD_LIBRARY_PATH={0}\0DISPLAY=:1\0".format(loader_path)).encode(
                "utf-8"
            )
        )
    return {
        "process_dir": process_dir,
        "workspace": workspace,
        "loader_a": loader_a,
        "loader_b": loader_b,
        "library": library,
    }
