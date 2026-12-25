#import "PSSpeech.h"

#import <AVFoundation/AVFoundation.h>
#import <UIKit/UIKit.h>

// VoiceOver drops an announcement that arrives while it is moving to a new
// screen, so one that would is held back until the move is over.
static const NSTimeInterval kSettle = 0.7;

static NSTimeInterval screenChangedAt = -1000;

static AVSpeechSynthesizer *synthesizer(void) {
    static AVSpeechSynthesizer *shared;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ shared = [AVSpeechSynthesizer new]; });
    return shared;
}

static void announce(NSString *text, BOOL interrupt) {
    NSMutableDictionary<NSAttributedStringKey, id> *how = [NSMutableDictionary dictionary];
    how[UIAccessibilitySpeechAttributeQueueAnnouncement] = @(!interrupt);
    if (@available(iOS 17.0, *)) {
        how[UIAccessibilitySpeechAttributeAnnouncementPriority] = UIAccessibilityPriorityHigh;
    }
    UIAccessibilityPostNotification(
        UIAccessibilityAnnouncementNotification,
        [[NSAttributedString alloc] initWithString:text attributes:how]);
}

void PSSay(NSString *text, BOOL interrupt) {
    if (text.length == 0) {
        return;
    }
    dispatch_async(dispatch_get_main_queue(), ^{
        if (!UIAccessibilityIsVoiceOverRunning()) {
            if (interrupt) {
                [synthesizer() stopSpeakingAtBoundary:AVSpeechBoundaryImmediate];
            }
            [synthesizer() speakUtterance:[AVSpeechUtterance speechUtteranceWithString:text]];
            return;
        }
        NSTimeInterval wait = screenChangedAt + kSettle
                              - NSProcessInfo.processInfo.systemUptime;
        if (wait <= 0) {
            announce(text, interrupt);
            return;
        }
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(wait * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{ announce(text, interrupt); });
    });
}

void PSStopSpeaking(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        [synthesizer() stopSpeakingAtBoundary:AVSpeechBoundaryImmediate];
    });
}

void PSScreenChanged(id focus) {
    screenChangedAt = NSProcessInfo.processInfo.systemUptime;
    UIAccessibilityPostNotification(UIAccessibilityScreenChangedNotification, focus);
}
