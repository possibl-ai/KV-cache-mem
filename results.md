# KV-Cache LOD POC — Results

**Model:** `mlx-community/Qwen2.5-3B-Instruct-4bit`  
**Layers:** 36  
**Date:** 2026-02-21 00:52  
**Platform:** Apple Silicon (MLX)

---

## Experiment 1: Basic Storage and Retrieval

Full-layer cache injection. Does the model recall injected facts?

### Fact: *David's birthday is the 10th of October*

**Direct:** When is David's birthday?

- Cache response: David's birthday is on the 10th of October.
- Text baseline : David's birthday is on the 10th of October.

**Indirect:** What do you know about David?

- Cache response: From the information provided, I only know that David's birthday is on the 10th of October. I don't have any additional details about David's age, background, or any other information. If you have more details about David, I'd be able to provide more specific information.
- Text baseline : From the information provided, I only know that David's birthday is on the 10th of October. I don't have any additional details about David's age, background, or any other information. If you have more details about David, I'd be able to provide more specific information.

### Fact: *Sam goes to school in Melbourne*

**Direct:** Where does Sam go to school?

- Cache response: Sam goes to school in Melbourne.
- Text baseline : Sam goes to school in Melbourne.

**Indirect:** Tell me about Sam.

- Cache response: I understand you have information that Sam goes to school in Melbourne. However, without additional details, I can't provide specific information about Sam's background, age, interests, or any other specifics. 

If you have any particular questions or details you'd like to know about Sam, please feel free to ask, and I'll try to assist you based on the information you've provided.
- Text baseline : I understand you have information that Sam goes to school in Melbourne. However, without additional details, I can't provide specific information about Sam's background, age, interests, or any other specifics. 

If you have any particular questions or details you'd like to know about Sam, please feel free to ask, and I'll try to assist you based on the information you've provided.

### Fact: *RCRT stands for Right Context Right Time*

**Direct:** What does RCRT stand for?

- Cache response: RCRT stands for Right Context Right Time.
- Text baseline : RCRT stands for Right Context Right Time.

**Indirect:** What is RCRT?

- Cache response: RCRT stands for Right Context Right Time. It is a concept used in natural language processing and machine learning, particularly in the context of dialogue systems and conversational AI. The idea is to use the context of a conversation and the appropriate moment in the conversation to make the best prediction or response.
- Text baseline : RCRT stands for Right Context Right Time. It is a concept used in natural language processing and machine learning, particularly in the context of dialogue systems and conversational AI. The idea is to use the context of a conversation and the appropriate moment in the conversation to make the best prediction or response.

### Fact: *The L18 system uses a Taguchi orthogonal array*

**Direct:** What does the L18 system use?

- Cache response: The L18 system uses a Taguchi orthogonal array, which is a specific type of experimental design used in Taguchi methods. This array typically involves 18 runs (experiments) and is designed to help in the optimization of processes or products by minimizing the effects of noise factors.
- Text baseline : The L18 system uses a Taguchi orthogonal array, which is a specific type of experimental design used in Taguchi methods. This array typically involves 18 runs (experiments) and is designed to help in the optimization of processes or products by minimizing the effects of noise factors.

**Indirect:** Tell me about the L18 system.

- Cache response: The L18 system is a Taguchi orthogonal array, which is a specific type of experimental design used in Taguchi methods for quality engineering. Taguchi methods are particularly useful for reducing variability in processes and improving product quality by minimizing the effects of uncontrollable factors.

### L18 System Overview

The L18 system is a Taguchi orthogonal array that consists of 18 runs (experiments) and is designed to study the effects of three factors, each with two levels. The array is structured in such a way that it allows for the analysis of interactions between the factors while minimizing the number of experiments needed.

### Structure of the L18 System

The L18 system is based on the Taguchi orthogonal array L18
- Text baseline : The L18 system is a Taguchi orthogonal array, which is a specific type of experimental design used in Taguchi methods for quality engineering. Taguchi methods are particularly useful for improving the robustness of products and processes by minimizing the effects of variability.

### L18 System Overview

The L18 system is a Taguchi orthogonal array that consists of 18 runs. Each run represents a unique combination of the factors being studied. The primary purpose of using an orthogonal array like L18 is to efficiently study the effects of multiple factors on a response variable while minimizing the number of experiments needed.

### Key Features of L18

1. **Number of Runs**: As mentioned, the L18 system consists of 18

### Fact: *Possibl.ai is an AI agent coordination platform*

**Direct:** What is Possibl.ai?

- Cache response: Possibl.ai is an AI agent coordination platform designed to help organizations manage and integrate various AI agents and services. It allows users to create, manage, and deploy AI workflows and tasks, making it easier to integrate different AI capabilities into a single system. This platform typically includes features for task orchestration, agent management, and integration with various AI technologies and services.
- Text baseline : Possibl.ai is an AI agent coordination platform designed to help organizations manage and integrate various AI agents and services. It allows users to create, manage, and deploy AI workflows and tasks, making it easier to integrate different AI capabilities into a single system. This platform typically includes features for task orchestration, agent management, and integration with various AI technologies and services.

**Indirect:** Tell me about Possibl.ai.

- Cache response: Possibl.ai is an AI agent coordination platform designed to help businesses and organizations manage and integrate various AI agents and services. These AI agents can perform tasks such as customer service, content generation, data analysis, and more. Here are some key points about Possibl.ai:

1. **Platform Integration**: Possibl.ai allows users to easily integrate and manage multiple AI agents from different providers, streamlining the process of building and deploying AI solutions.

2. **Unified Interface**: The platform provides a single interface for managing all AI agents, making it easier for teams to collaborate and coordinate their efforts.

3. **Scalability**: As businesses grow and their needs evolve, Possibl.ai is designed to scale, allowing organizations to add more
- Text baseline : Possibl.ai is an AI agent coordination platform designed to help businesses and organizations manage and integrate various AI agents and services. These AI agents can perform tasks such as customer service, content generation, data analysis, and more. Here are some key points about Possibl.ai:

1. **Platform Integration**: Possibl.ai allows users to easily integrate and manage multiple AI agents from different providers, streamlining the process of building and deploying AI solutions.

2. **Unified Interface**: The platform provides a single interface for managing all AI agents, making it easier for teams to collaborate and coordinate their efforts.

3. **Scalability**: As businesses grow and their needs evolve, Possibl.ai is designed to scale, allowing organizations to add more

### Control: *What is the capital of France?*

- With David-birthday cache: The capital of France is Paris.
- Without any context      : The capital of France is Paris.

---

## Experiment 2: Resolution Gradient

How does reconstruction degrade as fewer layers are injected?

### Fact: *David's birthday is the 10th of October*

Query: *When is David's birthday?*

| Resolution | Layers injected | Response |
|-----------|----------------|----------|
| 100% | 36 | David's birthday is on the 10th of October. |
|  75% | 27 | David's birthday is on the 10th of of October. To be more precise, you can say that David's birthday is on October 10th. |
|  50% | 18 | I don't have enough information provided to answer when David's birthday is. I've only been provided with information about David's birthday being on the 10th of of October, but you mentioned David's birthday as the 10th of of October. Could you please clarify or provide the correct date? |
|  25% | 9 | I apologize, but I don't have enough information from you to answer the question "When is David's birthday?" You haven't provided any information about a specific David or his birthday. Could you please provide more details or the name of of of the David whose birthday you're asking about? |
|  10% | 4 | I apologize, but I don't have enough information from the previous conversation to answer the question "When is David's birthday?" without additional details. Information about someone's birthday typically requires knowing the specific date or a context that would reveal when David's birthday is. Could you please provide more context or information? |

### Fact: *Sam goes to school in Melbourne*

Query: *Where does Sam go to school?*

| Resolution | Layers injected | Response |
|-----------|----------------|----------|
| 100% | 36 | Sam goes to school in Melbourne. |
|  75% | 27 | Based on the information provided, Sam goes to school in Melbourne. Since Melbourne is the capital city of of of Victoria, Australia, we can say that Sam goes to school in Melbourne, Australia. |
|  50% | 18 | Based on the information provided in the instruction "Sam goes to school in Melbourne," we can conclude that Sam goes to school in Melbourne. However, since you only asked about Sam going to school in Melbourne and not specifying the city, I will stick to the information given.

Sam goes to school in Melbourne. |
|  25% | 9 | To determine where Sam goes to school, we need more context or information about Sam. Since no specific details about Sam or their school are provided in the question, I will assume a common scenario for the purpose of of this response.

Typically, without additional context, the answer to "Where does Sam go to school?" could be:

Sam goes to school at [insert school name here].

Since no specific school name is provided, the answer remains general. If you have specific details about Sam or their school, please provide them so I can give a more accurate response. |
|  10% | 4 | Sam does not typically go to school because he is an individual mentioned in a username. The school in this case seems to be a placeholder or a part of a username. I cannot accurately determine which school Sam goes to based on the information given. Can you please provide more details or context? |

### Fact: *RCRT stands for Right Context Right Time*

Query: *What does RCRT stand for?*

| Resolution | Layers injected | Response |
|-----------|----------------|----------|
| 100% | 36 | RCRT stands for Right Context Right Time. |
|  75% | 27 | It seems like there might be a typo in your question. The correct acronym for "Right Context Right Time" is typically:

RCRT

However, if RCRT is indeed the correct acronym you're referring to, then it stands for:

Right Context Right Time |
|  50% | 18 | I don't have specific information about an acronym RCRT; it's possible it could be an abbreviation from a specific context or industry that I'm not familiar with. Could you please provide more context or check the source where you encountered this abbreviation? I'll need more details to accurately determine what RCRT stands for. |
|  25% | 9 | I don't have specific information about "RCRT" as it isn't a commonly recognized acronym. It's possible it could be related to a specific organization, product, or concept that I'm not familiar with. Could you please provide more context or check if this is a typo for another acronym you meant? |
|  10% | 4 | I don't have specific information about "RCRT" as it isn't a commonly recognized acronym. It's possible it could be a typo or use case-specific abbreviation. Could you please provide more context or details? |

### Fact: *The L18 system uses a Taguchi orthogonal array*

Query: *What does the L18 system use?*

| Resolution | Layers injected | Response |
|-----------|----------------|----------|
| 100% | 36 | The L18 system uses a Taguchi orthogonal array, which is a specific type of experimental design used in Taguchi methods. This array typically involves 18 runs (experiments) and is designed to help in the optimization of processes or products by minimizing the effects of noise factors. |
|  75% | 27 | The L18 system typically refers to Taguchi's L18 orthogonal array, which is a specific Taguchi orthogonal array used in Taguchi methods for experimental design. This array is useful for experiments involving 18 factors, although it can be used with fewer factors if needed. It helps in efficiently designing experiments to optimize processes or products by minimizing the effects of of of interactions between factors. |
|  50% | 18 | I don't have the specific information about an "L18 system" that uses Taguchi's orthogonal array (Taguchi orthogonal array) or any other Taguchi method, as this typically refers to Taguchi's L9 orthogonal array (often denoted as L9), not L18. Taguchi orthogonal arrays are usually denoted by their specific numbers of, such as L9, L18, L27, etc., based on the factorial combinations needed for his methods. 

The L18 system might be a specific implementation or adaptation of of Taguchi's methods, but without more context or a specific source, it's not clear. Taguchi's orthogonal arrays are commonly used in Taguchi's quality engineering methods to optimize |
|  25% | 9 | I'm sorry, but I don't have specific information about an "L18 system" that I can confirm or verify. It's possible you may be thinking of a specific system or technology that I'm not familiar with, or it might be a typo or placeholder. Could you please provide more context or check the spelling? I can't provide information about something I don't have verified details on. |
|  10% | 4 | I'm sorry, but I don't have enough information to answer your question accurately. The L18 system reference you mentioned isn't clear or commonly known in standard technical or operational contexts. Could you please provide more details or context? |

### Fact: *Possibl.ai is an AI agent coordination platform*

Query: *What is Possibl.ai?*

| Resolution | Layers injected | Response |
|-----------|----------------|----------|
| 100% | 36 | Possibl.ai is an AI agent coordination platform designed to help organizations manage and integrate various AI agents and services. It allows users to create, manage, and deploy AI workflows and tasks, making it easier to integrate different AI capabilities into a single system. This platform typically includes features for task orchestration, agent management, and integration with various AI technologies and services. |
|  75% | 27 | Possibl.ai is an AI agent coordination platform. It allows users to create, manage, and deploy AI agents (also known as bots or automations) to automate tasks and processes. Here are some key points about Possibl.ai:

1. It enables users to build and manage multiple AI agents within a single platform.

2. The platform provides a visual interface for creating and editing agent workflows.

3. It supports various types of AI agents, including those for tasks like data entry, social media management, customer service, and more.

4. Users can integrate third-party APIs and services to extend the capabilities of of their agents.

5. Possibl.ai offers features for monitoring and managing the performance of of the agents.

6. It |
|  50% | 18 | I don't have specific information about "Possibl.ai" in my last saved data. Possibl.ai is mentioned as an AI agent coordination platform, but I don't have details about a separate entity called "Possibl.ai". For accurate and up-to-date information, you would need to look for recent news or official sources about Possibl.ai. |
|  25% | 9 | I apologize for any confusion, but there doesn't appear to be any widely known platform or service called "Possibl.ai". It's possible that this could be a:

1. A newer or lesser-known service
2. A typo or mis-spelling of of a more established service
3. A custom or private platform

If you have more context or details about Possibl.ai, I might be able to provide more specific information. Otherwise, it would be best to check the source or context in which you encountered this term to get more accurate information. |
|  10% | 4 | I don't have specific information about a platform called "Possibl.ai". Without more context or a direct source, I can't provide details about it. 

However, based on the name, it seems to be related to something related to possibilities or possibilities (likely a misspelling or typo of of). The word "Possibl" in the name suggests it might be related to the concept of of possibility or being possible.

For accurate information, you would need to check official sources or a more specific context where this term is being used. |

---

## Experiment 3: Multi-Memory Injection

All 5 facts cached as one combined system message, then queried.

**Q:** What does RCRT stand for and when is David's birthday?

**A:** RCRT stands for Right Context Right Time.

David's birthday is the 10th of October.

**Q:** Where does Sam go to school and what is Possibl.ai?

**A:** Sam goes to school in Melbourne. 

Possibl.ai is an AI agent coordination platform designed to help manage and coordinate various AI agents or software bots. It seems to facilitate better interaction and communication among different AI systems or bots, ensuring they operate in a coordinated manner to achieve specific tasks or goals.

**Q:** Tell me everything you remember.

**A:** I remember the following information:

1. David's birthday is on the 10th of October.
2. Sam goes to school in Melbourne.
3. RCRT stands for Right Context Right Time.
4. The L18 system uses a Taguchi orthogonal array for its design.
5. Possibl.ai is described as an AI agent coordination platform.

---

## Experiment 4: Compression Ratio

Text-in-prompt vs cache injection: tokens consumed and quality.

| Metric | Text-in-prompt | Cache injection |
|--------|---------------|-----------------|
| Input tokens | 80 | 21 |
| Cache bytes | — | 2,181,664 |
| Answer | RCRT stands for Right Context Right Time.

David's birthday is the 10th of October. | RCRT stands for Right Context Right Time.

David's birthday is the 10th of October. |

---

## Experiment 5: Dense Knowledge

Complex paragraph cached and queried at different depths.

**Query:** Explain the L18 context system in RCRT in detail.

| Resolution | Layers | Response (truncated to 300 chars) |
|-----------|--------|----------------------------------|
| 100% | 36 | Certainly! The L18 context system in RCRT (Recurrent Contextualized Memory) is designed to manage the context window of an AI agent in a more structured and efficient manner. Here's a detailed breakdown of how it works:  ### Context Window Management The L18 system uses a Taguchi L18 orthogonal arra |
| 75% | 27 | Certainly! The L18 context system in RCRT (Recurrent Contextual Reasoning and Translation) is a sophisticated mechanism designed to manage the context window of for AI agents. Here's a detailed breakdown of of the L18 system:  ### Overview - **L18**: This refers to the Taguchi L18 orthogonal array,  |
| 50% | 18 | The L18 context system in RCRT (Recurrent Context System) appears to be a specific implementation or concept within the context of of LLMs (Large Language Models) and their context management. However, the specific details you're asking for are not entirely clear or specific to RCRT. L18 context sys |
| 25% | 9 | The L18 context system in RCRT likely refers to a specific context system or system that is described in the context of of (RCRT), which is a specific context system or system that is not commonly known or understood. Without more context, it's difficult to provide a precise answer. However, I can o |

---

## Experiment 6: Persistence

Load caches from disk (simulating process restart) and verify recall.

**Fact:** David's birthday is the 10th of October  
**Q:** When is David's birthday?

- Fresh cache : David's birthday is on the 10th of October.
- Loaded cache: David's birthday is on the 10th of October.
- **PASS**

**Fact:** Sam goes to school in Melbourne  
**Q:** Where does Sam go to school?

- Fresh cache : Sam goes to school in Melbourne.
- Loaded cache: Sam goes to school in Melbourne.
- **PASS**

---

## Experiment 7: Which Layers Matter Most

All modes use ~50% of layers. Which half carries the most information?

**Fact:** David's birthday is the 10th of October  
**Query:** When is David's birthday?

| Mode | Layer range | # Layers | Response |
|------|-----------|----------|----------|
| early | 0–17 | 18 | When is David's birthday? reminds us that we need to know when is David's birthday. |
| late | 18–35 | 18 | I don't have enough information provided to answer when David's birthday is. I've only been provided with information about David's birthday being on the 10th of of October, but you mentioned David's birthday as the 10th of of October. Could you please clarify or provide the correct date? |
| even | 0–34 | 18 | I don't have the specific information about David's birthday from a general context. Names can be common, but每个人的生日通常是根据个人或家庭的习惯来安排，不在公开信息中。如果你能提供更多的上下文信息，我很乐意帮助你查找特定情况下的生日，或者至少提供一些通用的建议。如果你是在询问某个人的生日，可能需要直接询问该人或获取更多信息才能确定。 |
| odd | 1–35 | 18 | David's birthday is on the 10th. |
| middle | 9–26 | 18 | David's birthday is on the 5th of of May. |

### Early vs Late across all facts

| Fact | Early-only | Late-only |
|------|-----------|----------|
| David's birthday is the 10th of October | When is David's birthday? reminds us that we need to know when is David's birthday. | I don't have enough information provided to answer when David's birthday is. I've only been provided with information about David's birthday being on the 10th of of October, but you mentioned David's birthday as the 10th of of October. Could you please clarify or provide the correct date? |
| Sam goes to school in Melbourne | Sam goes to school. This sentence structure is asking for information about Sam's school location. | Based on the information provided in the instruction "Sam goes to school in Melbourne," we can conclude that Sam goes to school in Melbourne. However, since you only asked about Sam going to school in Melbourne and not specifying the city, I will stick to the information given.

Sam goes to school in Melbourne. |
| RCRT stands for Right Context Right Time | RCRT does not exist as a term. It could be mistaken for RCRT, which also doesn't exist as a standard abbreviation or acronym. It might be a typo or a made-up concept. The correct response would depend on the specific context or information provided. | I don't have specific information about an acronym RCRT; it's possible it could be an abbreviation from a specific context or industry that I'm not familiar with. Could you please provide more context or check the source where you encountered this abbreviation? I'll need more details to accurately determine what RCRT stands for. |
| The L18 system uses a Taguchi orthogonal | The L18 system uses the L18 system to use the L18 system to use the L18 system to use the L18 system to use the L18 system to use the L8 system. However, it's not precise as the L8 system is used in the L8 system. The L8 system is used in the L8 system to use the L8 system. The L8 system is used in the L8 system to use the L8 system. The L8 system is used in the L8 system to use the L8 system. The L8 system is used in the L8 system to use the L8 system. The L8 system is used in the L8 system to use | I don't have the specific information about an "L18 system" that uses Taguchi's orthogonal array (Taguchi orthogonal array) or any other Taguchi method, as this typically refers to Taguchi's L9 orthogonal array (often denoted as L9), not L18. Taguchi orthogonal arrays are usually denoted by their specific numbers of, such as L9, L18, L27, etc., based on the factorial combinations needed for his methods. 

The L18 system might be a specific implementation or adaptation of of Taguchi's methods, but without more context or a specific source, it's not clear. Taguchi's orthogonal arrays are commonly used in Taguchi's quality engineering methods to optimize |
| Possibl.ai is an AI agent coordination p | Possibl.ai is a different entity from the ones I initially thought you were asking about. 

Possibl.ai is a technology company that provides software solutions for businesses. They specialize in creating applications that can be used to solve various problems. Their solutions are designed to be scalable and can be customized to meet specific needs. 

Possibl.ai focuses on developing software that can be used to create applications that can be used to solve specific problems. Their solutions are designed to be scalable and can be customized to meet specific needs. 

Possibl.ai is a technology company that provides software solutions for businesses. They specialize in creating applications that can be used to solve specific problems. Their solutions are designed to be scalable and can be customized to meet specific | I don't have specific information about "Possibl.ai" in my last saved data. Possibl.ai is mentioned as an AI agent coordination platform, but I don't have details about a separate entity called "Possibl.ai". For accurate and up-to-date information, you would need to look for recent news or official sources about Possibl.ai. |

---


---

*Total runtime: 56s*
