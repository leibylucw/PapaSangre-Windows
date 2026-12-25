// Everything the game says: VoiceOver when it is on, the system voice when not.
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Callable from any thread.
void PSSay(NSString *text, BOOL interrupt);
void PSStopSpeaking(void);

/// Tell VoiceOver the screen changed.  Main thread only.  Going through here
/// is what lets an announcement made at the same moment wait its turn.
void PSScreenChanged(id _Nullable focus);

NS_ASSUME_NONNULL_END
