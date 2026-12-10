"""Frozen ADS 2020 Update 2 Route A transport from the qualified Demo."""

from __future__ import print_function

import ctypes
import os


SUPPORTED_LIBRARY_SHA256 = (
    "9af88a49542465ec7fe17e8316bb7c930229d967bff506d8b367957916162eea"
)
MESSAGE_SIZE = 48
PAYLOAD_OFFSET = 0x28
EMPTY_STRING_VADDR = 0x338C8


class TransportError(RuntimeError):
    pass


class TransportResult(object):
    __slots__ = ("send_result", "terminal_type", "terminal_payload")

    def __init__(self, send_result, terminal_type, terminal_payload):
        self.send_result = send_result
        self.terminal_type = terminal_type
        self.terminal_payload = terminal_payload


def ael_quote(value):
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


def build_load_command(job_path):
    return 'AEL load("{0}");'.format(ael_quote(job_path))


def _take_c_string(pointer, libc):
    if not pointer.value:
        return ""
    try:
        return ctypes.string_at(pointer.value).decode("utf-8", "replace")
    finally:
        libc.free(ctypes.c_void_p(pointer.value))


def _load_api(library_path):
    api = ctypes.CDLL(library_path, mode=ctypes.RTLD_GLOBAL)
    api.aemx_initialize.argtypes = (
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_char_p),
    )
    api.aemx_initialize.restype = ctypes.c_int
    api.aemx_query_all_server_handles.argtypes = (
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
    )
    api.aemx_query_all_server_handles.restype = ctypes.c_int
    api.gemx_query_handle_address.argtypes = (
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    )
    api.gemx_query_handle_address.restype = ctypes.c_int
    api.gemx_query_status.argtypes = (
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_char),
    )
    api.gemx_query_status.restype = ctypes.c_int
    api.aemx_register_server.argtypes = (
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_int,
    )
    api.aemx_register_server.restype = ctypes.c_int
    api.aemx_command_server.argtypes = (ctypes.c_char_p, ctypes.c_int)
    api.aemx_command_server.restype = ctypes.c_int
    return api


def _configure_message_symbols(api):
    wait_done = api[
        "_Z22aemx_wait_for_done_msgiPN5eesof3ipc11GemxMessageE"
    ]
    wait_done.argtypes = (ctypes.c_int, ctypes.c_void_p)
    wait_done.restype = ctypes.c_int
    destroy = api["_ZN5eesof3ipc11GemxMessageD1Ev"]
    destroy.argtypes = (ctypes.c_void_p,)
    destroy.restype = None
    return wait_done, destroy


def _library_base(library_path):
    resolved = os.path.realpath(library_path)
    with open("/proc/self/maps", "r") as stream:
        for line in stream:
            fields = line.rstrip("\n").split(None, 5)
            if len(fields) != 6 or fields[2] != "00000000":
                continue
            if os.path.realpath(fields[5]) == resolved:
                return int(fields[0].split("-", 1)[0], 16)
    raise TransportError("cannot locate loaded GEMX library base")


def _initialize_hpeesofde(api, libc, portmapper):
    argv = (ctypes.c_char_p * 4)()
    argv[0], argv[1], argv[2], argv[3] = (
        b"ads-bridge-lite",
        b"-portmapper",
        str(portmapper).encode("ascii"),
        None,
    )
    argc = ctypes.c_int(3)
    if api.aemx_initialize(1, 300, ctypes.byref(argc), argv) != 1:
        raise TransportError("aemx_initialize failed")

    handles = (ctypes.c_int * 4096)()
    count = ctypes.c_int(0)
    if api.aemx_query_all_server_handles(handles, ctypes.byref(count)) != 1:
        raise TransportError("GEMX server query failed")
    if count.value < 0 or count.value > len(handles):
        raise TransportError("invalid GEMX server count")

    matches = []
    for index in range(count.value):
        address_a_pointer = ctypes.c_void_p()
        address_b_pointer = ctypes.c_void_p()
        if api.gemx_query_handle_address(
            handles[index],
            ctypes.byref(address_a_pointer),
            ctypes.byref(address_b_pointer),
        ) != 1:
            continue
        address_a = _take_c_string(address_a_pointer, libc)
        address_b = _take_c_string(address_b_pointer, libc)
        if ":hpeesofde:" in address_a or ":hpeesofde:" in address_b:
            matches.append((handles[index], address_a, address_b))
    if len(matches) != 1:
        raise TransportError(
            "expected one hpeesofde GEMX service, found {0}".format(
                len(matches)
            )
        )

    handle, address_a, address_b = matches[0]
    status = ctypes.c_int(-1)
    status_message = ctypes.create_string_buffer(4096)
    query_result = api.gemx_query_status(
        handle, ctypes.byref(status), status_message
    )
    if query_result != 1 or status.value != 0:
        raise TransportError(
            "target ADS GEMX service is not Idle: code={0}, text={1}".format(
                status.value,
                status_message.value.decode("utf-8", "replace"),
            )
        )

    server_index = api.aemx_register_server(
        address_a.encode("utf-8"), address_b.encode("utf-8"), handle
    )
    if server_index < 0:
        raise TransportError("aemx_register_server failed")
    return server_index


def _read_terminal(wait_done, destroy, server_index, sentinel):
    message = (ctypes.c_ubyte * MESSAGE_SIZE)()
    ctypes.c_void_p.from_buffer(message, PAYLOAD_OFFSET).value = sentinel
    if wait_done(server_index, ctypes.byref(message)) != 1:
        raise TransportError("terminal wait failed")
    try:
        message_type = ctypes.c_int.from_buffer(message, 0).value
        pointer = ctypes.c_void_p.from_buffer(message, PAYLOAD_OFFSET).value
        payload = ""
        if pointer and pointer != sentinel:
            payload = ctypes.string_at(pointer).decode("utf-8", "replace")
        return message_type, payload
    finally:
        destroy(ctypes.byref(message))


class Ads2020GemxTransport(object):
    def __init__(self, identity):
        if identity.library_sha256 != SUPPORTED_LIBRARY_SHA256:
            raise TransportError(
                "unsupported libgemx_nvt.so SHA-256: {0}".format(
                    identity.library_sha256
                )
            )
        self.identity = identity

    def send(self, command):
        api = _load_api(self.identity.library)
        libc = ctypes.CDLL(None)
        libc.free.argtypes = (ctypes.c_void_p,)
        libc.free.restype = None
        wait_done, destroy = _configure_message_symbols(api)
        sentinel = _library_base(self.identity.library) + EMPTY_STRING_VADDR
        server_index = _initialize_hpeesofde(
            api, libc, self.identity.portmapper
        )

        encoded = command.encode("utf-8")
        send_result = api.aemx_command_server(encoded, server_index)
        if send_result != 1:
            raise TransportError("aemx_command_server rejected the job")
        terminal_type, terminal_payload = _read_terminal(
            wait_done, destroy, server_index, sentinel
        )
        if terminal_type != 8:
            raise TransportError(
                "job did not end in GEMX type=8 DONE: type={0}".format(
                    terminal_type
                )
            )
        if terminal_payload != command:
            raise TransportError("DONE payload did not echo the submitted job")
        return TransportResult(send_result, terminal_type, terminal_payload)
