#import "PSAppDelegate.h"

#import <AVFoundation/AVFoundation.h>

#import "PSEvents.h"
#import "PSGamepad.h"
#import "PSGameViewController.h"
#import "PSPython.h"

static void activateAudio(void) {
    NSError *error = nil;
    if (![AVAudioSession.sharedInstance setActive:YES error:&error]) {
        NSLog(@"Papa Sangre: audio session: %@", error);
    }
}

static void suspendAudio(void) {
    PSPost(@"audio", @"", 0);
}

static void wakeAudio(void) {
    activateAudio();
    PSPost(@"audio", @"", 1);
}

@implementation PSAppDelegate {
    PSGamepad *_gamepad;
}

- (BOOL)application:(UIApplication *)application
    didFinishLaunchingWithOptions:(NSDictionary<UIApplicationLaunchOptionsKey, id> *)options {
    AVAudioSession *session = AVAudioSession.sharedInstance;
    // Playback: heard with the ring switch on silent, as a game that is only
    // sound has to be.
    [session setCategory:AVAudioSessionCategoryPlayback error:nil];
    [session setPreferredSampleRate:44100 error:nil];
    [session setPreferredIOBufferDuration:512.0 / 44100.0 error:nil];
    activateAudio();

    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(interrupted:)
                   name:AVAudioSessionInterruptionNotification object:session];
    [center addObserver:self selector:@selector(routeChanged:)
                   name:AVAudioSessionRouteChangeNotification object:session];

    // Long stretches are spent listening, not touching.
    application.idleTimerDisabled = YES;

    _gamepad = [PSGamepad new];
    [_gamepad start];
    PSStartGame();
    return YES;
}

- (UISceneConfiguration *)application:(UIApplication *)application
    configurationForConnectingSceneSession:(UISceneSession *)session
                                   options:(UISceneConnectionOptions *)options {
    UISceneConfiguration *configuration =
        [[UISceneConfiguration alloc] initWithName:nil sessionRole:session.role];
    configuration.delegateClass = [PSSceneDelegate class];
    return configuration;
}

// A phone call, an alarm, Siri.
- (void)interrupted:(NSNotification *)note {
    NSUInteger type = [note.userInfo[AVAudioSessionInterruptionTypeKey] unsignedIntegerValue];
    if (type == AVAudioSessionInterruptionTypeBegan) {
        PSPost(@"action", @"pause", 1);
        suspendAudio();
    } else {
        wakeAudio();
    }
}

// Headphones pulled out or switched off: without them there is no game.
- (void)routeChanged:(NSNotification *)note {
    NSUInteger reason = [note.userInfo[AVAudioSessionRouteChangeReasonKey] unsignedIntegerValue];
    if (reason == AVAudioSessionRouteChangeReasonOldDeviceUnavailable) {
        PSPost(@"action", @"pause", 1);
    }
}

@end

@implementation PSSceneDelegate

- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session
      options:(UISceneConnectionOptions *)options {
    if (![scene isKindOfClass:[UIWindowScene class]]) {
        return;
    }
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController = [PSGameViewController shared];
    [self.window makeKeyAndVisible];
}

// Also when a call or Control Center comes down over the game.
- (void)sceneWillResignActive:(UIScene *)scene {
    PSPost(@"action", @"pause", 1);
}

- (void)sceneDidEnterBackground:(UIScene *)scene {
    suspendAudio();
}

// iOS does not promise to say when an interruption ends, so ask for the sound
// back here as well.  Asking twice is harmless.
- (void)sceneDidBecomeActive:(UIScene *)scene {
    wakeAudio();
}

@end
