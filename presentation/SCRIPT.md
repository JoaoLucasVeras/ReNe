# ReNe presentation script
Speaker notes for each slide, in order. `[click]` marks where to advance a reveal.

## 1. ReNe

Hi everyone, I’m Joao, and my project is called ReNe, short for “renegotiate.”

Picture a car merging onto the freeway. With connected vehicles, it doesn’t have to just hope someone lets it in. It can talk to the cars around it and agree on a gap before it ever moves over.

But a lot can happen in the few seconds between making that deal and actually merging. Someone brakes, someone cuts in, a message shows up late. So the question I wanted to answer is pretty simple: once the deal is made and things start going wrong, should the car stick with it, back out, or try to work out a new one?

I’ll walk you through how I tested that, what I built, and why the answer ended up surprising me.

## 2. An accepted merge deal can go wrong before the car merges

So let’s make that concrete. The orange car is on the on-ramp. The two blue cars are on the freeway, and they’ve already agreed, over V2X, to open up that gap for it.

Now, three things can go wrong. The car in front can brake, and the gap shrinks. A human driver who isn’t part of the deal can cut right into it. Or, the sneaky one: the front car slows down but keeps broadcasting its old plan, so on paper everything still looks fine.

And all of this happens with messages that can arrive late or not at all, one decision per second, and a ramp that eventually runs out.

## 3. Can a learned manager decide when to continue, cancel or renegotiate an accepted merge agreement better than fixed rules, without reducing safety?

Which brings me to my research question. Can a learned manager, basically a small AI policy, decide when to keep, cancel or renegotiate one of these deals better than a fixed set of rules, without making anything less safe?

Going in, my hunch was yes. I expected it to hold on to deals that were still fine, and to give up on doomed ones earlier than a hand-written threshold would.

Keep that hypothesis in mind, because we’re going to come back to it.

## 4. Existing work decides whether to agree, not how to manage the deal afterwards

So what’s already out there? Most of the research focuses on the handshake itself. Wang and colleagues use conflict analysis to decide whether a merge request is even feasible. Iwashina’s group looks at when a car should accept a request in heavy traffic.

The closest thing to my project is a 2026 paper by Molina-Masegosa and colleagues, which adds a rule for cancelling a maneuver once it stops paying off. I adapted that rule and used it as one of my baselines.

What I noticed is that every one of these is a fixed rule. Nobody had tried learning how to manage a deal after it’s already been accepted.

## 5. One pipeline, where only the decision maker changes

Here’s what I built. Think of it like an assembly line. The simulator creates the merge, the V2X channel delivers messages with realistic delays and drops, and then every manager gets the exact same 58 pieces of information, including a quick prediction of whether the deal is going to work out.

The manager in the middle is the only thing I swap out. After it, there’s a safety shield that overrides anything unsafe, and the same driving controller for everyone.

I set it up this way on purpose: if one manager does better, it’s because it made better decisions, not because it saw more or took more risk.

## 6. Four managers, from simplest to learned

I compared four managers. B1 is the laziest possible strategy: never cancel, just ride it out and let the safety shield step in if it has to. That’s the floor.

B2 is the published rule I mentioned: cancel when the deal looks like it’s going to fail and there’s another gap you can go for.

B3 adds a bit of negotiation on top: ask to merge a second earlier or later if that looks better.

And B4 is the learned one, trained with PPO. It sees the same information and has the same buttons. It just has to figure out on its own when to press them.

## 7. A controlled, paired test on seeds nobody had seen

To test them fairly, I built a big grid of scenarios: light, medium and heavy traffic, different amounts of message delay and loss, and every type of disturbance. That’s 192 combinations, each run at eight ramp lengths, on five random seeds that nobody had touched during development.

That works out to 7,680 episodes per manager, and over 38,000 for the five PPO models together.

One ramp length, 280 meters, was never used in training, so it’s a true held-out test. And everything was locked in before I ran these seeds, so I couldn’t tweak anything after seeing the results.

A quick note on compute: I expected the GPU to win, but the network is so small that the simulator is the bottleneck, so the CPU with eight workers trained faster. Each PPO model got 300,000 steps, and I trained five of them with different seeds.

## 8. At first, the safety shield was making every decision

Now here’s where it gets interesting, because my first real result was a failure.

In all 972 of my early test scenarios, never-cancel and the published rule ended up in exactly the same place. The safety shield was jumping in first every single time, so the managers’ decisions didn’t matter at all.

So I dug into why, one step at a time. [click] The predictor kept saying “I don’t know,” mostly because cars were safe but never merged. [click] Cancelling had nowhere to go, so I added a fallback into the next gap. [click] The predictor assumed nobody changes speed, so I gave it the other cars’ acceleration. [click] And finally, I checked whether the ramp itself even leaves room for a decision.

## 9. Decisions only matter on 260–300 m ramps

And it turns out the ramp length matters a lot. This chart shows how often the published rule ends up somewhere different from never cancelling, at each ramp length.

If the ramp is too short, by the time you see trouble there’s nowhere left to go. If it’s too long, even a late reaction works out fine, so deciding early doesn’t help. There’s only a sweet spot, around 260 to 300 meters, where the decision actually changes the outcome.

So that’s what I trained on, with 280 meters held out for testing. Interestingly, cut-ins never leave room for a decision at any length.

## 10. If keeping the deal is worth nothing, PPO learns to cancel it

My first PPO runs cancelled every single deal, 768 out of 768, because the deal was worthless: the partner cars didn’t do anything differently once they’d agreed.

So I made the car behind actually make room, but only while the deal is active. After that, PPO kept 232 deals, compared to 220 for the published rule. I also removed a free head start from B3, and all of this happened before I locked anything in.

## 11. PPO beats the published rule, but not the simplest one

So, the big result. The light bars show whether the car merged at all, and you’ll notice they’re identical: 49.1 percent for every single manager.

The darker bars show how often it merged through the original deal. Never-cancel keeps the most, at 41.5 percent. PPO comes in at 40. The published rule and the timing rule are at 38.3.

So PPO does beat the published rule, by about 1.6 points, and that’s statistically significant. But it’s also significantly worse than just never cancelling. And not one manager caused a collision.

## 12. Same held-out scenario, four managers

Here’s what that looks like in practice. This is one held-out scenario, a 280-meter ramp where the front car brakes, replayed four times, once for each manager.

Never-cancel and PPO hold on to the deal and merge with their partners. The published rule sees the braking, gets nervous, cancels, and squeezes into a different gap on its own.

Both are perfectly safe. But only one of them actually kept the agreement, and that’s exactly the difference you saw in the numbers.

## 13. There was almost nothing left to win, and holding the deal costs the partner little

So never-cancel won. Could anything have beaten it? To find out, I built an oracle that cheats on purpose: at every decision it secretly tries cancelling, or shifting the merge by a second, peeks at how the episode ends, and keeps the best.

Even with that cheat, it finds a better move in only 2.8 percent of scenarios, worth about two points of deal merges. And not one manager, PPO included, caught any of those 161 cases.

A fair objection is that never-cancel is selfish, because the car behind slows down for us. But it gives up only about one and a half meters per second, and brakes hard for well under half a second. Cancelling early doesn’t spare it anything. So never-cancel wins because there was almost nothing left to win, not because the learning was weak.

## 14. When does the decision matter? When the world leaves room for it

After the main study, I asked the obvious follow-up: if the decision barely matters in my world, when would it matter? So I gave the merging car more options, like asking the car behind to make more room, and made the traffic more forgiving. For each new world, I first ran the cheating oracle, and only trained where it found room.

The grey bars are that room, and the orange bars are what PPO actually gained in merges. In the original world, there’s nothing to gain, and even training on exactly the right scenarios didn’t change that. But as soon as the world leaves room, PPO starts using it. With everything turned on, it merges 18 points more than never-cancel, beats every rule, and still has zero collisions.

The hand-written rules never gained a single merge in any world. So my answer to the research question becomes: a learned manager wins, but only where the world gives it a real decision to make. This part was done after the freeze, so treat it as exploratory.

## 15. What failed, why, and how we found out

So what did I actually learn? First, whether a car merges is decided by what goes wrong, not by who’s managing the deal. With no disturbance it always works; with a cut-in, almost never.

Second, in this setup, cancelling early never earned an extra merge. It just swapped a deal merge for a solo one, or for no merge at all.

Third, PPO did learn something real. It beat the published rule, just not the simplest one.

And the biggest lesson for me: every major problem I found came from careful measurement. The training curves looked great the whole time. The always-cancel model actually had the highest reward.

## 16. A learned manager only helps where the scenario leaves a real decision to make.

So, to wrap up: a learned manager can only help if the situation actually leaves a real decision to make. In my setup, that window turned out to be pretty narrow.

The natural next steps all try to widen it: longer or more flexible merge zones, traffic that reacts to what the merging car does, and smarter renegotiation, like picking a different gap or swapping the merge order.

All the code, models and results are on GitHub. Thanks for listening, and I’m happy to take any questions.
