/*
 * A python3 interpreter with the pyahocorasick extension built in (statically,
 * from src/pyahocorasick.c). mayhem/test.sh runs upstream's pytest suite with it,
 * so the code under test lives in a project executable, not in /usr/bin/python3.
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>

PyMODINIT_FUNC PyInit_ahocorasick(void);

int main(int argc, char **argv) {
    if (PyImport_AppendInittab("ahocorasick", PyInit_ahocorasick) != 0)
        return 1;
    return Py_BytesMain(argc, argv);
}
