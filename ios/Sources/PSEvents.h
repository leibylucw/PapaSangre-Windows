// What happens on the main thread, waiting for the game's thread to ask.
//
// Each event is (kind, name, value, when).  papasangre/input/ios_source.py is
// the only reader, and its docstring says what the kinds mean.
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

@interface PSEvent : NSObject
@property (nonatomic, copy) NSString *kind;
@property (nonatomic, copy) NSString *name;
@property (nonatomic) double value;
/// Seconds since boot, the clock UITouch.timestamp uses.
@property (nonatomic) NSTimeInterval when;
@end

void PSPost(NSString *kind, NSString *name, double value);
void PSPostAt(NSString *kind, NSString *name, double value, NSTimeInterval when);
NSArray<PSEvent *> *PSTakeEvents(void);

NS_ASSUME_NONNULL_END
