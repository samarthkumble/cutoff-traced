# Demo video (under 2 minutes, one take) and screenshots

## Screenshots (Win+Shift+S, then save into docs\screenshots\ with these names)

Open each link in Chrome at full width, where you're signed in to Sentry.

1. **01-ai-agents-overview.png**: Whole dashboard: Agent Runs, Duration, LLM Calls by Model, Tokens Used, Tool Calls.
   https://samarthkumbles-team.sentry.io/dashboard/11072474/?project=4512597789573120&statsPeriod=24h&environment=laptop
2. **02-model-details.png**: gemma4:e4b: calls, tokens, duration.
   https://samarthkumbles-team.sentry.io/dashboard/11072469/?project=4512597789573120&statsPeriod=24h&environment=laptop
3. **03-tool-details.png**: verify_field: call count and the error rate.
   https://samarthkumbles-team.sentry.io/dashboard/11072470/?project=4512597789573120&statsPeriod=24h&environment=laptop
4. **04-trace-retry-v5.png**: v5, a real email (r13): chat -> 8 verify_field (2 red) -> chat -> 8 verify_field. Open the Agent Activity tab if it reads better.
   https://samarthkumbles-team.sentry.io/explore/traces/trace/627d06afafc5449796c2817decb28e00/
5. **05-check-outcome.png**: The table: release x check_outcome counts. Scroll so the table and the chart both show.
   https://samarthkumbles-team.sentry.io/explore/traces/?project=4512597789573120&statsPeriod=24h&query=gen_ai.tool.name%3Averify_field%20environment%3Alaptop%20has%3Acutoff.check_outcome&groupBy=release&groupBy=cutoff.check_outcome&mode=aggregate
6. **06-arisinfra-deadline-v4.png**: v4, ArisInfra: click the first group's verify_field span for 'deadline' and show its attributes (check_outcome = accepted_wrong).
   https://samarthkumbles-team.sentry.io/explore/traces/trace/00443a519dc7497bb7a396d80aeebeb6/
7. **07-conversation.png**: Conversations tab -> open a 'Gulmohar Consulting' conversation (synthetic).
   https://samarthkumbles-team.sentry.io/explore/agents/?project=4512597789573120&statsPeriod=24h

Then tell Claude "screenshots saved". Claude checks each one for anything personal and adds the red boxes and labels.

## Video (Snipping Tool: Win+Shift+R, drag over the whole screen, Start)

Close WhatsApp, Gmail and other personal tabs first. Only synthetic emails appear on screen.

| Time | On screen | Say (or add as captions) |
|---|---|---|
| 0:00-0:12 | Screenshot 06 (the ArisInfra deadline span) | "My placement agent told me a drive had closed. The 'deadline' was the moment my placement office pressed Forward." |
| 0:12-0:35 | Double-click demo-trace.bat; the terminal starts reading the synthetic emails | "Cutoff runs Gemma 4 on my laptop through Ollama. Every model call and every code check is a Sentry span." |
| 0:35-0:55 | Dashboard 01, release filter v3 / v4 / v5 | "v4 cut output tokens by 38%. Then the checks started letting things through." |
| 0:55-1:20 | Explore 05 (check_outcome by release) | "Hand labels grade my checker. accepted_wrong went from 2 to 9: a forwarding header read as a deadline, and a branch list the model simply left out." |
| 1:20-1:40 | Trace 04 (v5 retry, the red Omitted span) | "v5 checks for what the model didn't say. The drive goes to 'check it yourself' instead of 'eligible'." |
| 1:40-1:55 | The table in the post | "If code checks the model, something has to check the code." |
