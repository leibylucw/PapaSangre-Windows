#import "PSEvents.h"

@implementation PSEvent
@end

static NSMutableArray<PSEvent *> *queue;
static NSObject *lock;

__attribute__((constructor)) static void setUp(void) {
    @autoreleasepool {
        queue = [NSMutableArray array];
        lock = [NSObject new];
    }
}

void PSPostAt(NSString *kind, NSString *name, double value, NSTimeInterval when) {
    PSEvent *event = [PSEvent new];
    event.kind = kind;
    event.name = name;
    event.value = value;
    event.when = when;
    @synchronized (lock) {
        [queue addObject:event];
    }
}

void PSPost(NSString *kind, NSString *name, double value) {
    PSPostAt(kind, name, value, NSProcessInfo.processInfo.systemUptime);
}

NSArray<PSEvent *> *PSTakeEvents(void) {
    @synchronized (lock) {
        NSArray<PSEvent *> *taken = [queue copy];
        [queue removeAllObjects];
        return taken;
    }
}
