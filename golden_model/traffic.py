"""Deterministic synthetic AI-style traffic for Project 2.

No model weights, datasets, APIs, or external traffic captures are used.
The small word patterns only exercise message size and burst behavior.
"""

KV_CACHE_MESSAGES = [
    [0x10000000 | (index * 17 + word) for word in range(length)]
    for index, length in enumerate([8, 8, 16, 4])
]

MOE_MESSAGES = [
    [0x20000000 | (expert << 16) | word for word in range(length)]
    for expert, length in [(0, 4), (2, 12), (1, 8), (3, 4), (2, 4)]
]

BURST_MESSAGES = [
    [0x30000000 | (message * 31 + word) for word in range(length)]
    for message, length in enumerate([1, 2, 3, 4, 4, 3, 2, 1, 8])
]


def flatten(messages):
    return [word for message in messages for word in message]
