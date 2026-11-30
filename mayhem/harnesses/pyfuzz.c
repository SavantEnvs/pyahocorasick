/*
 * libFuzzer shim that embeds CPython with the pyahocorasick extension linked in
 * statically (src/pyahocorasick.c, built with the sanitizers), and hands each
 * input to the `fuzz(data: bytes)` function of a Python driver
 * (mayhem/harnesses/<target>.py, compiled into DRIVER_SRC by build.sh).
 *
 * The interpreter uses the plain malloc allocator (not pymalloc), so the
 * string/bytes buffers the extension reads are separate heap blocks that ASan
 * guards. The driver catches the exceptions the extension raises for invalid
 * input; anything else escaping (e.g. SystemError: a C function returned NULL
 * without an exception) is a bug in the extension and aborts.
 *
 * Kept across inputs: the interpreter and the driver's module, both read-only
 * after initialisation (the driver defines functions/constants only).
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>
#include <stdlib.h>

#include "driver_src.h"   /* generated: static const unsigned char DRIVER_SRC[] */

PyMODINIT_FUNC PyInit_ahocorasick(void);

static PyObject *fuzz_fn;

static void die(const char *what) {
    fprintf(stderr, "pyfuzz: %s\n", what);
    if (PyErr_Occurred())
        PyErr_Print();
    abort();
}

int LLVMFuzzerInitialize(int *argc, char ***argv) {
    (void)argc; (void)argv;
    if (PyImport_AppendInittab("ahocorasick", PyInit_ahocorasick) != 0)
        die("AppendInittab failed");

    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.allocator = PYMEM_ALLOCATOR_MALLOC;
    PyStatus st = Py_PreInitialize(&pre);
    if (PyStatus_Exception(st))
        Py_ExitStatusException(st);

    PyConfig cfg;
    PyConfig_InitIsolatedConfig(&cfg);
    cfg.install_signal_handlers = 0;   /* libFuzzer owns the signals */
    cfg.site_import = 0;
    cfg.write_bytecode = 0;
    st = Py_InitializeFromConfig(&cfg);
    PyConfig_Clear(&cfg);
    if (PyStatus_Exception(st))
        Py_ExitStatusException(st);

    PyObject *mod = PyImport_AddModule("__fuzzdriver__");
    if (!mod)
        die("cannot create driver module");
    PyObject *globals = PyModule_GetDict(mod);
    if (PyDict_SetItemString(globals, "__builtins__", PyEval_GetBuiltins()) != 0)
        die("cannot set builtins");
    PyObject *r = PyRun_String((const char *)DRIVER_SRC, Py_file_input, globals, globals);
    if (!r)
        die("driver failed to load");
    Py_DECREF(r);
    fuzz_fn = PyDict_GetItemString(globals, "fuzz");
    if (!fuzz_fn || !PyCallable_Check(fuzz_fn))
        die("driver has no fuzz()");
    Py_INCREF(fuzz_fn);
    return 0;
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    PyObject *b = PyBytes_FromStringAndSize((const char *)data, (Py_ssize_t)size);
    if (!b)
        die("PyBytes_FromStringAndSize failed");
    PyObject *r = PyObject_CallOneArg(fuzz_fn, b);
    Py_DECREF(b);
    if (!r)
        die("unexpected exception escaped the driver");
    Py_DECREF(r);
    return 0;
}
