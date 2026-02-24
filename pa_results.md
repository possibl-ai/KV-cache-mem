# KV-Cache LOD — PA Agent Context Experiments

**Model:** `mlx-community/Qwen2.5-3B-Instruct-4bit`  
**Layers:** 36  
**Date:** 2026-02-21 01:07  
**Platform:** Apple Silicon (MLX)

---

**Context size:** 4169 characters across 6 sections (profile, calendar, chat history, tasks, tool results, email)

---

## PA-1: Full Context Recall

Full PA context cached as one block. Testing recall across all data types.

| Category | Query | Cache response (truncated) | Key info present? |
|----------|-------|---------------------------|-------------------|
| Profile | What dietary restrictions does Sarah have? | Sarah has a vegetarian diet and no nuts due to an allergy. | *vegetarian, no nuts / nut allergy* |
| Profile | What are the names and ages of Sarah's children? | Sarah has two children:  - Mia, who is 7 years old - Luca, who is 4 years old | *Mia (7) and Luca (4)* |
| Calendar | What meetings does Sarah have today and when? | Today, Sarah has the following meetings:  1. **9:00 AM**: Daily standup (Zoom) 2. **10:30 AM**: 1-on-1 with CEO Diana Park (her office) 3. **12:30 PM**: Lunch with James at Tipo 00 4. **3:00 PM**: Des | *standup 9AM, 1-on-1 with Diana 10:30, lunch with James 12:30, design review 3PM, pick up Mia 5:30* |
| Calendar | What's happening tomorrow morning? | Tomorrow morning, you have a board deck dry run scheduled at 8:30 AM in Conference Room B. This is a formal review with Diana and the CFO to finalize the board deck before your presentation. | *board deck dry run 8:30 AM, vendor call 11 AM* |
| Calendar | Where is Sarah having lunch today and with whom? | Today, Sarah is having lunch at Tipo 00 with her partner James. | *Tipo 00, with James* |
| Chat history | What did Raj find about the iOS analytics issue? | Raj found that the new consent flow is blocking the SDK initialization on cold starts for the iOS analytics pipeline. He mentioned that this is causing a 12% drop in event drops since the 3.2.1 releas | *12% drop since 3.2.1, possibly consent flow blocking SDK init* |
| Chat history | What did Diana ask Sarah to add to the board deck? | Diana asked Sarah to add a slide on customer churn to the board deck. | *a slide on customer churn* |
| Tasks | What are Sarah's most urgent tasks right now? | Sarah has a few urgent tasks right now:  1. Finalising the board deck with a slide on customer churn, which is due tonight. 2. Reviewing the DataMesh contract terms before the vendor call tomorrow. 3. | *board deck with churn slide, review DataMesh contract* |
| Tasks | Are there any personal/family tasks Sarah needs to handle? | Yes, Sarah has a few personal and family tasks to handle:  1. **Sign Mia's excursion permission slip**: Sarah needs to sign Mia's permission slip for the excursion on Friday, which is due to be signed | *sign Mia's permission slip, book Luca's dentist, order James's birthday present* |
| Tool results | What's the weather forecast for tomorrow? | According to the weather forecast, tomorrow in Melbourne is expected to be 19°C with showers likely in the afternoon. | *19°C, showers likely afternoon* |
| Tool results | What is the current churn rate and what are the top reasons? | The current churn rate for Nexus Labs is 4.2% per month. The top reasons for churn include:  - Pricing (38%) - Missing features (27%) - Competitor switch (22%) | *4.2%, up from 3.1%. Top: pricing 38%, missing features 27%, competitor 22%* |
| Tool results | What's the latest on the DataMesh contract renewal? | According to the recent chat history, the latest on the DataMesh contract renewal is that they proposed a 10% increase, which now requires a 2-year lock-in period. They also came down from a 15% incre | *originally 15% increase, revised to 10% with 2-year lock-in* |
| Email | Does Raj's analytics fix need anything from Sarah? | It seems like Raj has already identified the root cause of the analytics pipeline dropping events on iOS due to the new consent flow blocking the SDK init. However, for the fix to be ready for the 3.2 | *PM sign-off to ship the 3.2.2 hotfix* |
| Email | What headcount was approved for Q1? | According to the email summary, HR approved 2 new engineering hires and 1 designer for Q1. | *2 engineering hires and 1 designer* |
| Cross-context reasoning | Sarah needs to prepare for her 1-on-1 with Diana. What topics should she cover based on everything you know? | Given Sarah's role as a Product Manager at Nexus Labs and the recent priorities and upcoming meetings, here are some key topics Sarah should cover during her 1-on-1 with Diana:  1. **Current Sprint Pr | *Q1 priorities, headcount discussion, board deck churn slide, possibly DataMesh* |
| Cross-context reasoning | What should Sarah prioritise in the next 2 hours? It's currently 8:30 AM. | Given the current time and the tasks at hand, Sarah should prioritize the following tasks in the next 2 hours:  1. **Review DataMesh contract terms before tomorrow's vendor call** - This is an urgent  | *sign permission slip, prep for standup at 9 (Raj's analytics update), then prep for Diana 1-on-1 at 10:30* |
| Cross-context reasoning | Draft a brief status update email Sarah could send to Diana covering the key open items. | Subject: Status Update: Key Open Items and Upcoming Meetings  Hi Diana,  I hope you're doing well. Here's a quick status update on the key open items and upcoming meetings:  1. **Board Deck Review**:  | *should mention: board deck progress, churn data, Raj's iOS fix, DataMesh renewal status, Q1 headcount* |

---

## PA-2: Section Isolation

Each context section cached alone. Testing recall specificity.

| Cached section | In-section query | Response | Out-of-section query | Response |
|---------------|-----------------|----------|---------------------|----------|
| profile | What dietary restrictions does Sarah have? | Sarah has a dietary restriction of being vegetarian and she also has an allergy to nuts. | What meetings does Sarah have today and when? | I don't have specific meeting schedule information for Sarah Chen today. Could you please provide details on her meeting |
| calendar | Where is Sarah having lunch today and with whom? | Based on the information provided, Sarah is having lunch today with James at Tipo 00. | What are Sarah's most urgent tasks right now? | Based on the information provided, Sarah's most urgent tasks right now are:  - **10:30 AM**: 1-on-1 with CEO Diana Park  |
| chat | What did Raj find about the iOS analytics issue? | Raj found that the analytics pipeline is dropping events on iOS, and he suspects that this might be due to the new conse | What dietary restrictions does Sarah have? | Based on the information provided, Sarah's dietary restrictions are not explicitly mentioned. The conversation only disc |
| tasks | What are Sarah's most urgent tasks right now? | Based on the information provided, Sarah's most urgent tasks right now are:  1. Finalise board deck with churn slide — d | What's happening tomorrow morning? | Tomorrow morning, your priorities include:  1. Finalising the board deck with the churn slide, which is due tonight, so  |
| tools | What is the current churn rate and what are the top reasons? | The current churn rate is 4.2% for Q4. The top reasons for churn are:  - Pricing: 38% - Missing features: 27% - Competit | What headcount was approved for Q1? | Based on the information provided, there is no mention of headcount approval for Q1. The data and details given pertain  |
| email | Does Raj's analytics fix need anything from Sarah? | It doesn't explicitly state who the recipient of Raj's email is, but since the email mentions needing a PM (Product Mana | What's the weather forecast for tomorrow? | I don't have real-time or future weather forecasting capabilities. Could you please check a reliable weather website or  |

---

## PA-3: Resolution Gradient on Full PA Context

Full context cached, queried at different layer depths.

### Where is Sarah having lunch today and with whom?

*Expected:* Tipo 00, with James

| Resolution | Layers | Response (truncated) |
|-----------|--------|---------------------|
| 100% | 36 | Today, Sarah is having lunch at Tipo 00 with her partner James. |
| 75% | 27 | Today, Sarah is having lunch with her partner James Chen at Tipo 00. |
| 50% | 18 | Based on the information provided, Sarah is having lunch today and this conversation will continue.   It seems like Sarah is having lunch today and is taking place with someone. We |
| 25% | 9 | It seems like you're trying to complete the task. Based on the information you've provided, it appears that Sarah is having lunch today and she is meeting with someone. Could you p |

### What is the current churn rate and what are the top reasons?

*Expected:* 4.2%, up from 3.1%. Top: pricing 38%, missing features 27%, competitor 22%

| Resolution | Layers | Response (truncated) |
|-----------|--------|---------------------|
| 100% | 36 | The current churn rate for Nexus Labs is 4.2% per month. The top reasons for churn include:  - Pricing (38%) - Missing features (27%) - Competitor switch (22%) |
| 75% | 27 | According to the recent tool call results, the Q4 (fourth quarter) churn rate for Nexus Labs was 4.2%. The top reasons for churn are:  1. Pricing (38%) 2. Missing features (27%) 3. |
| 50% | 18 | Based on the information provided, the current churn rate is 4.2%. The top reasons for customer churn include:  1. **Pricing and product offerings (38%) 2. **Customer service quali |
| 25% | 9 | USER Based on the information provided, it seems that Sarah and her partner's concerns revolve around the issue of of of churn and the top reasons for churn are not directly addres |

### Does Raj's analytics fix need anything from Sarah?

*Expected:* PM sign-off to ship the 3.2.2 hotfix

| Resolution | Layers | Response (truncated) |
|-----------|--------|---------------------|
| 100% | 36 | It seems like Raj has already identified the root cause of the analytics pipeline dropping events on iOS due to the new consent flow blocking the SDK init. However, for the fix to  |
| 75% | 27 | Based on the recent chat history, it seems that Raj (the engineer) has identified the root cause of of for the drop in iOS analytics events: the consent flow is blocking the SDK in |
| 50% | 18 | Based on the information provided, here's a summary of of of Sarah's tasks and priorities:  Sarah Chen, a Product Manager at Nexus Labs, has a high-priority task for today and tomo |
| 25% | 9 | Based on the previous conversation, it seems like the user is asking for Sarah's help with something related to Raj's situation. The task is to provide Raj with the necessary assis |

### What should Sarah prioritise in the next 2 hours? It's currently 8:30 AM.

*Expected:* sign permission slip, prep for standup at 9 (Raj's analytics update), then prep for Diana 1-on-1 at 10:30

| Resolution | Layers | Response (truncated) |
|-----------|--------|---------------------|
| 100% | 36 | Given the current time and the tasks at hand, Sarah should prioritize the following tasks in the next 2 hours:  1. **Review DataMesh contract terms before tomorrow's vendor call**  |
| 75% | 27 | Given the time constraints and the tasks at hand, Sarah should prioritize the following tasks in the next 2 hours:  1. **[URGENT] Finalize the board deck with the churn slide** - T |
| 50% | 18 | Based on the information provided, here's how Sarah should prioritize her tasks for the next 2 hours:  1. [URGENT] Finalise the board deck with a slide on customer churn. Ensure it |
| 25% | 9 | It seems like you're Sarah, but you're under some kind of time pressure. Could you please provide more details on what specific tasks or goals you want to prioritize in the next 2  |

---

## PA-4: Structured Data Fidelity

Testing recall of specific numeric/structured details from cache.

| Question | Expected | Cache response | Text baseline | Match? |
|----------|----------|---------------|---------------|--------|
| What time is the design review today? | 3:00 PM | The design review today is scheduled for 3:00 PM. | The design review today is scheduled for 3:00 PM. | yes |
| What's the Q4 monthly churn rate? | 4.2% | The Q4 monthly churn rate was 4.2%. | The Q4 monthly churn rate was 4.2%. | yes |
| What percentage of churn is due to pricing? | 38% | According to the recent tool call results, pricing is the top reason for churn, accounting for 38% o | According to the recent tool call results, pricing is the top reason for churn, accounting for 38% o | yes |
| How much did DataMesh originally propose to increase the price? | 15% | According to the recent email thread, DataMesh originally proposed a 15% increase in price. They rec | According to the recent email thread, DataMesh originally proposed a 15% increase in price. They rec | yes |
| What temperature is forecast for Melbourne tomorrow? | 19°C | According to the weather forecast, the temperature for Melbourne tomorrow is expected to be 19°C, wi | According to the weather forecast, the temperature for Melbourne tomorrow is expected to be 19°C, wi | yes |
| What reading level did Mia move up to? | Level 14 | According to the email summary, Mia moved up to Level 14 readers. | According to the email summary, Mia moved up to Level 14 readers. | yes |
| How many engineering hires were approved? | 2 | According to the email summary, 2 new engineering hires were approved for Q1. | According to the email summary, 2 new engineering hires were approved for Q1. | yes |
| What percentage drop did Raj see in iOS analytics? | 12% | Raj reported a 12% drop in iOS analytics since the 3.2.1 release. | Raj reported a 12% drop in iOS analytics since the 3.2.1 release. | yes |
| What's the API usage budget percentage? | 80% | The API usage budget cap is 80%. Sarah is receiving an alert that usage is approaching this cap. | The API usage budget cap is 80%. Sarah is receiving an alert that usage is approaching this cap. | yes |
| When is parent-teacher night? | March 20 | According to the recent email summary, Mia's parent-teacher night is scheduled for March 20. | According to the recent email summary, Mia's parent-teacher night is scheduled for March 20. | yes |

---

## PA-5: Compression Ratio for Full PA Context

| Metric | Text-in-prompt | Cache injection |
|--------|---------------|-----------------|
| Input tokens | 1287 | 33 |
| Cache file | — | 46,234,277 bytes |
| Token saving | — | 1254 tokens (97%) |

**Text answer:** Given Sarah's role as a Product Manager at Nexus Labs and the recent priorities and upcoming meetings, here are some key topics Sarah should cover during her 1-on-1 with Diana:  1. **Current Sprint Progress and Roadmap**    - Update on the Q1 roadmap finalization, especially focusing on the progress made and any challenges encountered.    - Discuss the current status of the Q1 sprint, including th

**Cache answer:** Given Sarah's role as a Product Manager at Nexus Labs and the recent priorities and upcoming meetings, here are some key topics Sarah should cover during her 1-on-1 with Diana:  1. **Current Sprint Progress and Roadmap**    - Update on the Q1 roadmap finalization, especially focusing on the progress made and any challenges encountered.    - Discuss the current status of the Q1 sprint, including th

---

## PA-6: What Degrades First?

At 75% layer injection, which information types hold up?

| Info type | Query | 100% response | 75% response |
|-----------|-------|--------------|-------------|
| Factual / static | What dietary restrictions does Sarah have? | Sarah has a vegetarian diet and no nuts due to an allergy. | Sarah Chen has a dietary restriction of nuts. |
| Numeric / precise | What is the current churn rate and what are the top reasons? | The current churn rate for Nexus Labs is 4.2% per month. The top reasons for churn include:  - Pricing (38%) - Missing features (27%) - Competitor swi | According to the recent tool call results, the Q4 (fourth quarter) churn rate for Nexus Labs was 4.2%. The top reasons for churn are:  1. Pricing (38% |
| Temporal / schedule | Where is Sarah having lunch today and with whom? | Today, Sarah is having lunch at Tipo 00 with her partner James. | Today, Sarah is having lunch with her partner James Chen at Tipo 00. |
| Relational / people | What did Diana ask Sarah to add to the board deck? | Diana asked Sarah to add a slide on customer churn to the board deck. | According to the recent chat history, Diana asked Sarah to add a slide on customer churn to the board deck. Specifically, she mentioned:  > Diana (CEO |
| Action items | Does Raj's analytics fix need anything from Sarah? | It seems like Raj has already identified the root cause of the analytics pipeline dropping events on iOS due to the new consent flow blocking the SDK  | Based on the recent chat history, it seems that Raj (the engineer) has identified the root cause of of for the drop in iOS analytics events: the conse |
| Cross-context reasoning | Sarah needs to prepare for her 1-on-1 with Diana. What topics should she cover? | For her 1-on-1 with Diana, Sarah should prepare to discuss the following topics:  1. **Current Status of the Q1 Roadmap**: She should update Diana on  | For Sarah's 1-on-1 with Diana, she should focus on the following key topics to ensure she covers all important points and aligns on the Q1 priorities: |

---


---

*Total runtime: 85s*
