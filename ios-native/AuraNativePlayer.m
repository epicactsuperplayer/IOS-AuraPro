#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>
#import <MediaPlayer/MediaPlayer.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import <math.h>

// Compiled into the app target with ARC. No Python callbacks or Kivy clock in playback.
static char AuraItemID;
static void *AuraQueueContext = &AuraQueueContext;
static void *AuraItemContext = &AuraItemContext;
static double AuraSeconds(CMTime t) {
    double n = CMTimeGetSeconds(t);
    return isfinite(n) && n >= 0 ? n : 0;
}
@interface AuraNativePlayer : NSObject
@property(nonatomic,strong) AVQueuePlayer *player;
@property(nonatomic,strong) AVPlayerItem *observed;
@property(nonatomic,copy) NSArray<NSDictionary *> *tracks;
@property(nonatomic,strong) NSMutableSet<NSString *> *failed;
@property(nonatomic,copy) NSString *errorText;
@property(nonatomic,copy) NSString *artPath;
@property(nonatomic,strong) MPMediaItemArtwork *artwork;
@property(nonatomic,strong) id periodic;
@property(nonatomic) BOOL wantsPlay, repeatOne, shuffle, interruptedPlaying, seeking;
@property(nonatomic) NSUInteger serial, seekSerial;
+ (NSString *)requestJSON:(NSString *)json;
- (NSDictionary *)handle:(NSDictionary *)r;
- (void)reconcile;
- (void)publish;
- (void)fill;
- (BOOL)startID:(NSString *)ident;
- (BOOL)step:(NSInteger)direction;
- (BOOL)resumePlayback;
- (void)pausePlayback;
- (BOOL)seekSeconds:(double)seconds;
- (void)stopPlayback;
- (void)installCommands;
- (void)failCurrent:(AVPlayerItem *)item error:(NSString *)message;
@end

@implementation AuraNativePlayer
+ (instancetype)shared {
    static AuraNativePlayer *instance;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ instance = [AuraNativePlayer new]; });
    return instance;
}
+ (NSString *)requestJSON:(NSString *)json {
    __block NSString *result;
    void (^work)(void) = ^{
        @try {
            NSData *data = [json dataUsingEncoding:NSUTF8StringEncoding];
            id req = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
            NSDictionary *response = [req isKindOfClass:NSDictionary.class] ? [[self shared] handle:req] : @{@"ok":@NO,@"error":@"Invalid request"};
            NSData *out = [NSJSONSerialization dataWithJSONObject:response options:0 error:NULL];
            result = out ? [[NSString alloc] initWithData:out encoding:NSUTF8StringEncoding] : @"{\"ok\":false,\"error\":\"JSON encoding failed\"}";
        } @catch (NSException *e) {
            NSData *out = [NSJSONSerialization dataWithJSONObject:@{@"ok":@NO,@"error":e.reason ?: @"Native exception"} options:0 error:NULL];
            result = [[NSString alloc] initWithData:out encoding:NSUTF8StringEncoding];
        }
    };
    if (NSThread.isMainThread) work(); else dispatch_sync(dispatch_get_main_queue(), work);
    return result;
}
- (instancetype)init {
    if (!(self = [super init])) return nil;
    _tracks = @[]; _failed = [NSMutableSet set]; _errorText = @"";
    _player = [AVQueuePlayer queuePlayerWithItems:@[]];
    _player.actionAtItemEnd = AVPlayerActionAtItemEndAdvance;
    _player.allowsExternalPlayback = YES;
    [_player addObserver:self forKeyPath:@"currentItem" options:NSKeyValueObservingOptionNew context:AuraQueueContext];
    [_player addObserver:self forKeyPath:@"timeControlStatus" options:NSKeyValueObservingOptionNew context:AuraQueueContext];
    NSNotificationCenter *nc = NSNotificationCenter.defaultCenter;
    [nc addObserver:self selector:@selector(itemFailed:) name:AVPlayerItemFailedToPlayToEndTimeNotification object:nil];
    [nc addObserver:self selector:@selector(interruption:) name:AVAudioSessionInterruptionNotification object:nil];
    [nc addObserver:self selector:@selector(routeChanged:) name:AVAudioSessionRouteChangeNotification object:nil];
    [nc addObserver:self selector:@selector(mediaReset:) name:AVAudioSessionMediaServicesWereResetNotification object:nil];
    __weak typeof(self) weakSelf = self;
    _periodic = [_player addPeriodicTimeObserverForInterval:CMTimeMakeWithSeconds(4, 600) queue:dispatch_get_main_queue() usingBlock:^(CMTime t) { [weakSelf reconcile]; [weakSelf publish]; }];
    [self installCommands];
    return self;
}
- (void)dealloc {
    if (_periodic) [_player removeTimeObserver:_periodic];
    [_player removeObserver:self forKeyPath:@"currentItem" context:AuraQueueContext];
    [_player removeObserver:self forKeyPath:@"timeControlStatus" context:AuraQueueContext];
    [_observed removeObserver:self forKeyPath:@"status" context:AuraItemContext];
    [_observed removeObserver:self forKeyPath:@"duration" context:AuraItemContext];
    [NSNotificationCenter.defaultCenter removeObserver:self];
}
- (NSString *)itemID:(AVPlayerItem *)item { return item ? objc_getAssociatedObject(item, &AuraItemID) : nil; }
- (NSString *)currentID { return [self itemID:self.player.currentItem]; }
- (NSDictionary *)record:(NSString *)ident {
    if (!ident) return nil;
    for (NSDictionary *r in self.tracks) if ([r[@"id"] isEqualToString:ident]) return r;
    return nil;
}
- (NSString *)nextFrom:(NSString *)ident direction:(NSInteger)d repeat:(BOOL)repeat {
    NSMutableArray<NSString *> *valid = [NSMutableArray array];
    for (NSDictionary *r in self.tracks) if (![self.failed containsObject:r[@"id"]]) [valid addObject:r[@"id"]];
    if (!valid.count) return nil;
    if (repeat && self.repeatOne && ident && [valid containsObject:ident]) return ident;
    if (self.shuffle && valid.count > 1) {
        if (ident) [valid removeObject:ident];
        return valid[arc4random_uniform((uint32_t)valid.count)];
    }
    NSUInteger i = ident ? [valid indexOfObject:ident] : NSNotFound;
    if (i == NSNotFound) return d < 0 ? valid.lastObject : valid.firstObject;
    NSInteger j = ((NSInteger)i + (d < 0 ? -1 : 1) + (NSInteger)valid.count) % (NSInteger)valid.count;
    return valid[(NSUInteger)j];
}
- (AVPlayerItem *)makeItem:(NSString *)ident {
    NSDictionary *r = [self record:ident];
    NSString *file = r[@"file"];
    if (!file.length || ![NSFileManager.defaultManager fileExistsAtPath:file]) {
        self.errorText = [NSString stringWithFormat:@"Missing file: %@", r[@"title"] ?: ident ?: @""];
        if (ident) [self.failed addObject:ident];
        return nil;
    }
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:file] options:nil];
    AVPlayerItem *item = [AVPlayerItem playerItemWithAsset:asset];
    objc_setAssociatedObject(item, &AuraItemID, ident, OBJC_ASSOCIATION_COPY_NONATOMIC);
    return item;
}
- (void)fill {
    // Keep the next two items ready, including a distinct item for a repeated track.
    if (!self.player.currentItem) return;
    NSUInteger tries = 0;
    while (self.player.items.count < 3 && tries++ < self.tracks.count + 3) {
        AVPlayerItem *last = self.player.items.lastObject;
        NSString *next = [self nextFrom:[self itemID:last] direction:1 repeat:YES];
        if (!next) break;
        AVPlayerItem *item = [self makeItem:next];
        if (!item) continue;
        if ([self.player canInsertItem:item afterItem:last]) [self.player insertItem:item afterItem:last];
        else { [self.failed addObject:next]; self.errorText = @"Could not queue audio item"; }
    }
}
- (void)rebuildTail {
    AVPlayerItem *current = self.player.currentItem;
    for (AVPlayerItem *item in [self.player.items copy]) if (item != current) [self.player removeItem:item];
    [self fill];
}
- (BOOL)activate {
    AVAudioSession *session = AVAudioSession.sharedInstance;
    NSError *error = nil;
    if (![session setCategory:AVAudioSessionCategoryPlayback mode:AVAudioSessionModeDefault options:0 error:&error] || ![session setActive:YES error:&error]) {
        self.errorText = error.localizedDescription ?: @"Cannot activate audio session";
        return NO;
    }
    return YES;
}
- (BOOL)startID:(NSString *)ident {
    if (![self record:ident]) { self.errorText = @"Track not found"; return NO; }
    AVPlayerItem *item = [self makeItem:ident];
    if (!item) return NO;
    if (![self activate]) return NO;
    self.seeking = NO; self.seekSerial++;
    self.wantsPlay = YES; self.interruptedPlaying = NO;
    [self.player pause]; [self.player removeAllItems];
    if (![self.player canInsertItem:item afterItem:nil]) { self.errorText = @"Cannot open track"; self.wantsPlay = NO; [self reconcile]; return NO; }
    [self.player insertItem:item afterItem:nil];
    [self reconcile]; [self.player play]; [self publish];
    return YES;
}
- (BOOL)step:(NSInteger)direction {
    NSString *next = [self nextFrom:self.currentID direction:direction repeat:NO];
    return next ? [self startID:next] : NO;
}
- (BOOL)resumePlayback {
    self.interruptedPlaying = NO;
    if (!self.player.currentItem) { [self.failed removeAllObjects]; return [self step:1]; }
    if (![self activate]) return NO;
    self.wantsPlay = YES; [self.player play]; [self publish]; return YES;
}
- (void)pausePlayback {
    self.wantsPlay = NO; self.interruptedPlaying = NO;
    [self.player pause]; [self publish];
}
- (void)stopPlayback {
    [self pausePlayback]; self.seekSerial++; self.seeking = NO;
    [self.player removeAllItems]; [self reconcile];
    [AVAudioSession.sharedInstance setActive:NO withOptions:AVAudioSessionSetActiveOptionNotifyOthersOnDeactivation error:NULL];
}
- (BOOL)seekSeconds:(double)seconds {
    AVPlayerItem *item = self.player.currentItem;
    double duration = item ? AuraSeconds(item.duration) : 0;
    if (!item || item.status != AVPlayerItemStatusReadyToPlay || duration <= 0 || !isfinite(seconds)) return NO;
    seconds = fmax(0, fmin(seconds, fmax(0,duration - 0.02)));
    NSUInteger token = ++self.seekSerial;
    self.seeking = YES;
    [item cancelPendingSeeks];
    __weak typeof(self) weakSelf = self;
    [self.player seekToTime:CMTimeMakeWithSeconds(seconds, 600) toleranceBefore:kCMTimeZero toleranceAfter:kCMTimeZero completionHandler:^(BOOL finished) {
        dispatch_async(dispatch_get_main_queue(), ^{
            AuraNativePlayer *s = weakSelf;
            if (!s || s.seekSerial != token || s.player.currentItem != item) return;
            s.seeking = NO;
            if (!finished) s.errorText = @"Seek did not complete";
            [s publish];
        });
    }];
    return YES;
}
- (void)failCurrent:(AVPlayerItem *)item error:(NSString *)message {
    if (item != self.player.currentItem) return;
    NSString *ident = [self itemID:item];
    if (ident) [self.failed addObject:ident];
    self.errorText = [NSString stringWithFormat:@"%@ — %@", [self record:ident][@"title"] ?: @"Audio", message ?: @"Playback failed"];
    NSLog(@"AuraNativePlayer: %@", self.errorText);
    BOOL resume = self.wantsPlay;
    // Remove all prequeued copies of the failed file; do not loop forever.
    for (AVPlayerItem *queued in [self.player.items copy]) if (queued != item && [[self itemID:queued] isEqualToString:ident]) [self.player removeItem:queued];
    [self.player advanceToNextItem];
    if (!self.player.currentItem && resume) {
        NSString *next = [self nextFrom:ident direction:1 repeat:NO];
        if (next && [self startID:next]) return;
    }
    [self reconcile];
    if (resume && self.player.currentItem) [self.player play];
}
- (void)reconcile {
    AVPlayerItem *current = self.player.currentItem;
    if (current != self.observed) {
        [self.observed removeObserver:self forKeyPath:@"status" context:AuraItemContext];
        [self.observed removeObserver:self forKeyPath:@"duration" context:AuraItemContext];
        self.observed = current; self.serial++; self.seekSerial++; self.seeking = NO;
        if (current) {
            [current addObserver:self forKeyPath:@"status" options:NSKeyValueObservingOptionNew context:AuraItemContext];
            [current addObserver:self forKeyPath:@"duration" options:NSKeyValueObservingOptionNew context:AuraItemContext];
        } else self.wantsPlay = NO;
    }
    if (current && current.status == AVPlayerItemStatusFailed) { [self failCurrent:current error:current.error.localizedDescription]; return; }
    [self fill]; [self publish];
}
- (void)observeValueForKeyPath:(NSString *)keyPath ofObject:(id)object change:(NSDictionary *)change context:(void *)context {
    if (context == AuraQueueContext || context == AuraItemContext) {
        dispatch_async(dispatch_get_main_queue(), ^{ [self reconcile]; });
    } else [super observeValueForKeyPath:keyPath ofObject:object change:change context:context];
}
- (void)itemFailed:(NSNotification *)n {
    AVPlayerItem *item = n.object;
    NSString *error = [n.userInfo[AVPlayerItemFailedToPlayToEndTimeErrorKey] localizedDescription];
    dispatch_async(dispatch_get_main_queue(), ^{ [self failCurrent:item error:error]; });
}
- (void)interruption:(NSNotification *)n {
    NSDictionary *u = n.userInfo;
    dispatch_async(dispatch_get_main_queue(), ^{
        if ([u[AVAudioSessionInterruptionTypeKey] unsignedIntegerValue] == AVAudioSessionInterruptionTypeBegan) {
            self.interruptedPlaying = self.wantsPlay; self.wantsPlay = NO; [self.player pause]; [self publish];
        } else {
            BOOL resume = self.interruptedPlaying && ([u[AVAudioSessionInterruptionOptionKey] unsignedIntegerValue] & AVAudioSessionInterruptionOptionShouldResume);
            self.interruptedPlaying = NO; if (resume) [self resumePlayback];
        }
    });
}
- (void)routeChanged:(NSNotification *)n {
    if ([n.userInfo[AVAudioSessionRouteChangeReasonKey] unsignedIntegerValue] == AVAudioSessionRouteChangeReasonOldDeviceUnavailable) dispatch_async(dispatch_get_main_queue(), ^{ [self pausePlayback]; });
}
- (void)mediaReset:(NSNotification *)n {
    dispatch_async(dispatch_get_main_queue(), ^{ [self stopPlayback]; self.errorText = @"iOS audio services reset; press Play to restart"; });
}
- (void)publish {
    NSDictionary *r = [self record:self.currentID];
    MPNowPlayingInfoCenter *center = MPNowPlayingInfoCenter.defaultCenter;
    if (!r) { center.nowPlayingInfo = nil; return; }
    NSMutableDictionary *info = [@{MPMediaItemPropertyTitle:r[@"title"] ?: @"Aura Pro", MPMediaItemPropertyArtist:r[@"artist"] ?: @"Unknown artist", MPNowPlayingInfoPropertyElapsedPlaybackTime:@(AuraSeconds(self.player.currentTime)), MPNowPlayingInfoPropertyPlaybackRate:@(self.player.rate), MPNowPlayingInfoPropertyDefaultPlaybackRate:@1.0, MPNowPlayingInfoPropertyIsLiveStream:@NO} mutableCopy];
    double d = self.player.currentItem ? AuraSeconds(self.player.currentItem.duration) : 0;
    if (d > 0) info[MPMediaItemPropertyPlaybackDuration] = @(d);
    NSString *cover = r[@"cover"] ?: @"";
    if (![self.artPath isEqualToString:cover]) {
        self.artPath = cover; self.artwork = nil;
        UIImage *im = cover.length ? [UIImage imageWithContentsOfFile:cover] : nil;
        if (im && im.size.width > 0 && im.size.height > 0) self.artwork = [[MPMediaItemArtwork alloc] initWithBoundsSize:im.size requestHandler:^UIImage *(CGSize size){ return im; }];
    }
    if (self.artwork) info[MPMediaItemPropertyArtwork] = self.artwork;
    center.nowPlayingInfo = info;
    MPRemoteCommandCenter *cc = MPRemoteCommandCenter.sharedCommandCenter;
    cc.changePlaybackPositionCommand.enabled = d > 0;
    cc.nextTrackCommand.enabled = self.tracks.count > 0;
    cc.previousTrackCommand.enabled = self.tracks.count > 0;
}
- (void)installCommands {
    MPRemoteCommandCenter *cc = MPRemoteCommandCenter.sharedCommandCenter;
    __weak typeof(self) weakSelf = self;
    void (^bind)(MPRemoteCommand *, NSString *) = ^(MPRemoteCommand *cmd, NSString *action) {
        cmd.enabled = YES;
        [cmd addTargetWithHandler:^MPRemoteCommandHandlerStatus(MPRemoteCommandEvent *event) {
            __block BOOL ok = NO;
            void (^work)(void) = ^{
                AuraNativePlayer *s = weakSelf;
                if (!s) return;
                if ([action isEqualToString:@"play"]) ok = [s resumePlayback];
                else if ([action isEqualToString:@"pause"]) { [s pausePlayback]; ok = YES; }
                else if ([action isEqualToString:@"toggle"]) { if (s.wantsPlay) { [s pausePlayback]; ok = YES; } else ok = [s resumePlayback]; }
                else if ([action isEqualToString:@"next"]) ok = [s step:1];
                else if ([action isEqualToString:@"prev"]) ok = [s step:-1];
                else if ([event isKindOfClass:MPChangePlaybackPositionCommandEvent.class]) ok = [s seekSeconds:((MPChangePlaybackPositionCommandEvent *)event).positionTime];
            };
            if (NSThread.isMainThread) work(); else dispatch_sync(dispatch_get_main_queue(), work);
            return ok ? MPRemoteCommandHandlerStatusSuccess : MPRemoteCommandHandlerStatusCommandFailed;
        }];
    };
    bind(cc.playCommand,@"play"); bind(cc.pauseCommand,@"pause"); bind(cc.togglePlayPauseCommand,@"toggle");
    bind(cc.nextTrackCommand,@"next"); bind(cc.previousTrackCommand,@"prev"); bind(cc.changePlaybackPositionCommand,@"seek");
    cc.changePlaybackPositionCommand.enabled = NO;
}
- (NSDictionary *)handle:(NSDictionary *)r {
    NSString *action = r[@"action"];
    BOOL ok = YES;
    if ([action isEqualToString:@"playlist"]) {
        NSArray *newTracks = r[@"tracks"];
        if (![newTracks isKindOfClass:NSArray.class]) ok = NO;
        else if (![self.tracks isEqualToArray:newTracks]) {
            self.tracks = newTracks; [self.failed removeAllObjects];
            if (self.currentID && ![self record:self.currentID]) [self stopPlayback];
            else [self rebuildTail];
        }
    } else if ([action isEqualToString:@"play"]) {
        self.errorText = @""; [self.failed removeAllObjects]; ok = [self startID:r[@"id"]];
    } else if ([action isEqualToString:@"pause"]) [self pausePlayback];
    else if ([action isEqualToString:@"resume"]) { self.errorText = @""; ok = [self resumePlayback]; }
    else if ([action isEqualToString:@"next"]) { self.errorText = @""; ok = [self step:1]; }
    else if ([action isEqualToString:@"prev"]) { self.errorText = @""; ok = [self step:-1]; }
    else if ([action isEqualToString:@"seek"]) { self.errorText = @""; ok = [self seekSeconds:[r[@"seconds"] doubleValue]]; }
    else if ([action isEqualToString:@"repeat"]) { self.repeatOne = [r[@"enabled"] boolValue]; [self rebuildTail]; }
    else if ([action isEqualToString:@"shuffle"]) { self.shuffle = [r[@"enabled"] boolValue]; [self rebuildTail]; }
    else if ([action isEqualToString:@"stop"]) [self stopPlayback];
    else if (![action isEqualToString:@"status"]) ok = NO;
    if (![action isEqualToString:@"status"] || self.player.currentItem != self.observed) [self reconcile];
    AVPlayerItem *item = self.player.currentItem;
    return @{@"ok":@(ok), @"id":self.currentID ?: @"", @"serial":@(self.serial), @"position":@(item ? AuraSeconds(self.player.currentTime) : 0), @"duration":@(item ? AuraSeconds(item.duration) : 0), @"playing":@(self.wantsPlay && item != nil), @"seeking":@(self.seeking), @"error":self.errorText ?: @""};
}
@end

// Ensure the runtime-only Objective-C class survives Release dead stripping.
__attribute__((constructor)) static void AuraKeepClass(void) { [AuraNativePlayer class]; }
