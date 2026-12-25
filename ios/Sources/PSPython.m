#define PY_SSIZE_T_CLEAN
#import "PSPython.h"

#import <AudioToolbox/AudioToolbox.h>
#import <Python/Python.h>
#import <UIKit/UIKit.h>

#import "PSEvents.h"
#import "PSGameViewController.h"
#import "PSSpeech.h"

#pragma mark - Decoding

// The whole of a sound file as interleaved 16-bit samples at its own rate, by
// Apple's decoder, which is what the original's CASoundFile used.
static NSMutableData *decodeFile(NSString *path, UInt32 *channels, double *rate,
                                 OSStatus *status) {
    ExtAudioFileRef file = NULL;
    *status = ExtAudioFileOpenURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], &file);
    if (*status != noErr) {
        return nil;
    }
    AudioStreamBasicDescription source = {0};
    UInt32 size = sizeof(source);
    *status = ExtAudioFileGetProperty(file, kExtAudioFileProperty_FileDataFormat,
                                      &size, &source);
    AudioStreamBasicDescription wanted = {0};
    if (*status == noErr) {
        wanted.mSampleRate = source.mSampleRate;
        wanted.mFormatID = kAudioFormatLinearPCM;
        wanted.mFormatFlags = kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked;
        wanted.mChannelsPerFrame = source.mChannelsPerFrame;
        wanted.mBitsPerChannel = 16;
        wanted.mFramesPerPacket = 1;
        wanted.mBytesPerFrame = 2 * wanted.mChannelsPerFrame;
        wanted.mBytesPerPacket = wanted.mBytesPerFrame;
        *status = ExtAudioFileSetProperty(file, kExtAudioFileProperty_ClientDataFormat,
                                          sizeof(wanted), &wanted);
    }
    NSMutableData *samples = [NSMutableData data];
    const UInt32 chunkFrames = 16384;
    NSMutableData *chunk =
        [NSMutableData dataWithLength:chunkFrames * MAX(wanted.mBytesPerFrame, 2u)];
    while (*status == noErr) {
        AudioBufferList buffers;
        buffers.mNumberBuffers = 1;
        buffers.mBuffers[0].mNumberChannels = wanted.mChannelsPerFrame;
        buffers.mBuffers[0].mDataByteSize = (UInt32)chunk.length;
        buffers.mBuffers[0].mData = chunk.mutableBytes;
        UInt32 frames = chunkFrames;
        *status = ExtAudioFileRead(file, &frames, &buffers);
        if (*status != noErr || frames == 0) {
            break;
        }
        [samples appendBytes:chunk.bytes length:frames * wanted.mBytesPerFrame];
    }
    ExtAudioFileDispose(file);
    *channels = wanted.mChannelsPerFrame;
    *rate = wanted.mSampleRate;
    return *status == noErr ? samples : nil;
}

// The mean of the channels, halves to even: loader.to_mono, without numpy.
static void averageChannels(NSMutableData *samples, UInt32 channels) {
    int16_t *data = samples.mutableBytes;
    NSUInteger frames = samples.length / (2 * channels);
    for (NSUInteger i = 0; i < frames; i++) {
        int32_t sum = 0;
        for (UInt32 c = 0; c < channels; c++) {
            sum += data[i * channels + c];
        }
        data[i] = (int16_t)lrint((double)sum / channels);
    }
    samples.length = frames * 2;
}

#pragma mark - The _papasangre_ios module

// Every function runs on the game's thread, holding the GIL.  Whatever touches
// the screen is sent to the main thread and never waited for.

static PyObject *ps_events(PyObject *self, PyObject *args) {
    @autoreleasepool {
        NSArray<PSEvent *> *events = PSTakeEvents();
        NSTimeInterval now = NSProcessInfo.processInfo.systemUptime;
        PyObject *list = PyList_New(0);
        if (!list) {
            return NULL;
        }
        for (PSEvent *event in events) {
            PyObject *item = Py_BuildValue("(ssdd)", event.kind.UTF8String,
                                           event.name.UTF8String, event.value,
                                           MAX(0.0, now - event.when));
            if (!item || PyList_Append(list, item) < 0) {
                Py_XDECREF(item);
                Py_DECREF(list);
                return NULL;
            }
            Py_DECREF(item);
        }
        return list;
    }
}

static PyObject *ps_say(PyObject *self, PyObject *args) {
    const char *text;
    int interrupt;
    if (!PyArg_ParseTuple(args, "sp", &text, &interrupt)) {
        return NULL;
    }
    @autoreleasepool {
        PSSay(@(text), interrupt != 0);
    }
    Py_RETURN_NONE;
}

static PyObject *ps_stop_speaking(PyObject *self, PyObject *args) {
    PSStopSpeaking();
    Py_RETURN_NONE;
}

// [(label, adjustable, enabled), ...]; nil with a Python error set if it is not.
static NSArray<PSMenuRow *> *rowsFrom(PyObject *list) {
    NSMutableArray<PSMenuRow *> *rows = [NSMutableArray array];
    for (Py_ssize_t i = 0; i < PyList_Size(list); i++) {
        PyObject *item = PyList_GetItem(list, i);        // borrowed
        const char *label;
        int adjustable, enabled;
        if (!item || !PyArg_ParseTuple(item, "spp", &label, &adjustable, &enabled)) {
            return nil;
        }
        PSMenuRow *row = [PSMenuRow new];
        row.label = @(label);
        row.adjustable = adjustable != 0;
        row.enabled = enabled != 0;
        [rows addObject:row];
    }
    return rows;
}

static PyObject *ps_show_menu(PyObject *self, PyObject *args) {
    long serial, index;
    const char *title;
    PyObject *list;
    if (!PyArg_ParseTuple(args, "lsO!l", &serial, &title, &PyList_Type, &list, &index)) {
        return NULL;
    }
    @autoreleasepool {
        NSArray<PSMenuRow *> *rows = rowsFrom(list);
        if (!rows) {
            return NULL;
        }
        NSString *heading = @(title);
        dispatch_async(dispatch_get_main_queue(), ^{
            [PSGameViewController.shared showMenu:serial title:heading rows:rows index:index];
        });
    }
    Py_RETURN_NONE;
}

static PyObject *ps_update_menu(PyObject *self, PyObject *args) {
    long serial, index;
    PyObject *list;
    if (!PyArg_ParseTuple(args, "lO!l", &serial, &PyList_Type, &list, &index)) {
        return NULL;
    }
    @autoreleasepool {
        NSArray<PSMenuRow *> *rows = rowsFrom(list);
        if (!rows) {
            return NULL;
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            [PSGameViewController.shared updateMenu:serial rows:rows index:index];
        });
    }
    Py_RETURN_NONE;
}

static PyObject *ps_hide_menu(PyObject *self, PyObject *args) {
    dispatch_async(dispatch_get_main_queue(), ^{
        [PSGameViewController.shared hideMenu];
    });
    Py_RETURN_NONE;
}

static PyObject *ps_decode(PyObject *self, PyObject *args) {
    const char *path;
    int mono;
    if (!PyArg_ParseTuple(args, "sp", &path, &mono)) {
        return NULL;
    }
    @autoreleasepool {
        NSString *file = @(path);
        NSMutableData *samples;
        UInt32 channels = 0;
        double rate = 0;
        OSStatus status = noErr;
        Py_BEGIN_ALLOW_THREADS
        samples = decodeFile(file, &channels, &rate, &status);
        if (samples && mono && channels > 1) {
            averageChannels(samples, channels);
            channels = 1;
        }
        Py_END_ALLOW_THREADS
        if (!samples) {
            return PyErr_Format(PyExc_OSError, "could not decode %s (error %d)",
                                path, (int)status);
        }
        return Py_BuildValue("(y#Ii)", (const char *)samples.bytes,
                             (Py_ssize_t)samples.length, (unsigned int)channels, (int)rate);
    }
}

static PyObject *ps_mono_audio(PyObject *self, PyObject *args) {
    return PyBool_FromLong(UIAccessibilityIsMonoAudioEnabled());
}

static PyObject *ps_bundle_path(PyObject *self, PyObject *args) {
    @autoreleasepool {
        return PyUnicode_FromString(NSBundle.mainBundle.bundlePath.fileSystemRepresentation);
    }
}

static PyObject *ps_documents_path(PyObject *self, PyObject *args) {
    @autoreleasepool {
        NSString *path = NSSearchPathForDirectoriesInDomains(
            NSDocumentDirectory, NSUserDomainMask, YES).firstObject;
        return PyUnicode_FromString(path.fileSystemRepresentation);
    }
}

static PyMethodDef methods[] = {
    {"events", ps_events, METH_NOARGS, "Everything that has happened: (kind, name, value, age)."},
    {"say", ps_say, METH_VARARGS, "say(text, interrupt)"},
    {"stop_speaking", ps_stop_speaking, METH_NOARGS, NULL},
    {"show_menu", ps_show_menu, METH_VARARGS, "show_menu(serial, title, rows, index)"},
    {"update_menu", ps_update_menu, METH_VARARGS, "update_menu(serial, rows, index)"},
    {"hide_menu", ps_hide_menu, METH_NOARGS, NULL},
    {"decode", ps_decode, METH_VARARGS, "decode(path, mono) -> (samples, channels, rate)"},
    {"mono_audio", ps_mono_audio, METH_NOARGS, NULL},
    {"bundle_path", ps_bundle_path, METH_NOARGS, NULL},
    {"documents_path", ps_documents_path, METH_NOARGS, NULL},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef definition = {
    PyModuleDef_HEAD_INIT, "_papasangre_ios",
    "What the iOS app does for the game.", -1, methods,
};

static PyObject *makeModule(void) {
    return PyModule_Create(&definition);
}

#pragma mark - The interpreter

static PyStatus addPath(PyConfig *config, NSString *path) {
    wchar_t *wide = Py_DecodeLocale(path.fileSystemRepresentation, NULL);
    PyStatus status = PyWideStringList_Append(&config->module_search_paths, wide);
    PyMem_RawFree(wide);
    return status;
}

static PyStatus startPython(void) {
    PyImport_AppendInittab("_papasangre_ios", makeModule);

    PyPreConfig before;
    PyPreConfig_InitIsolatedConfig(&before);
    before.utf8_mode = 1;
    PyStatus status = Py_PreInitialize(&before);
    if (PyStatus_Exception(status)) {
        return status;
    }

    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.buffered_stdio = 0;
    config.write_bytecode = 0;               // the bundle is read-only
    config.use_system_logger = 1;
    config.install_signal_handlers = 0;      // not the main thread

    NSString *resources = NSBundle.mainBundle.resourcePath;
    wchar_t *home = Py_DecodeLocale(
        [resources stringByAppendingPathComponent:@"python"].fileSystemRepresentation, NULL);
    status = PyConfig_SetString(&config, &config.home, home);
    PyMem_RawFree(home);
    if (!PyStatus_Exception(status)) {
        status = PyConfig_Read(&config);
    }
    if (!PyStatus_Exception(status)) {
        status = addPath(&config, [resources stringByAppendingPathComponent:@"app"]);
    }
    if (!PyStatus_Exception(status)) {
        status = addPath(&config, [resources stringByAppendingPathComponent:@"app/apps"]);
    }
    if (!PyStatus_Exception(status)) {
        status = Py_InitializeFromConfig(&config);
    }
    PyConfig_Clear(&config);
    return status;
}

static void runGame(void) {
    PyStatus status = startPython();
    if (PyStatus_Exception(status)) {
        NSLog(@"Papa Sangre: Python did not start: %s",
              status.err_msg ? status.err_msg : "no reason given");
    } else {
        // console.run speaks a crash and writes it to crash.log.
        PyRun_SimpleString("import play\n"
                           "from papasangre.util import console\n"
                           "console.run(play.main)\n");
    }
    dispatch_async(dispatch_get_main_queue(), ^{
        [PSGameViewController.shared gameEnded];
    });
}

void PSStartGame(void) {
    NSThread *thread = [[NSThread alloc] initWithBlock:^{ runGame(); }];
    thread.name = @"Papa Sangre";
    thread.stackSize = 8 << 20;
    // Footsteps are timed on this thread.
    thread.qualityOfService = NSQualityOfServiceUserInteractive;
    [thread start];
}
