"""
Configuration and constants for Snowflake ID Generator.

Defines the bit structure, epoch, and related constants used in ID generation.
"""

# Twitter Epoch: November 4, 2010, in milliseconds
# Using a custom epoch (not Unix epoch) reduces timestamp values and conserves bits
TWITTER_EPOCH = 1288834974657

# Bit allocations for 64-bit ID structure
TIMESTAMP_BITS = 41  # Milliseconds since epoch (~69 years range)
NODE_ID_BITS = 10    # Supports up to 1024 nodes
SEQUENCE_BITS = 12   # Supports up to 4096 IDs per millisecond per node

# Bit shift amounts for constructing the final ID
# Timestamp is shifted left by the combined bits of node_id and sequence
TIMESTAMP_SHIFT = NODE_ID_BITS + SEQUENCE_BITS  # 22 bits
NODE_ID_SHIFT = SEQUENCE_BITS  # 12 bits

# Masks for extracting components from 64-bit ID (for debugging/validation)
SEQUENCE_MASK = (1 << SEQUENCE_BITS) - 1  # 0xFFF (4095)
NODE_ID_MASK = (1 << NODE_ID_BITS) - 1   # 0x3FF (1023)
TIMESTAMP_MASK = (1 << TIMESTAMP_BITS) - 1  # 0x1FFFFFFFFFF

# Maximum values for each component
MAX_NODE_ID = (1 << NODE_ID_BITS) - 1     # 1023
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1   # 4095
MAX_TIMESTAMP = (1 << TIMESTAMP_BITS) - 1  # ~281 trillion ms (~69 years)

# ID Lifespan
# With 41-bit timestamps since custom epoch, IDs are valid for ~69 years
# from Twitter Epoch (Nov 4, 2010) until ~Nov 4, 2079
ID_LIFESPAN_YEARS = 69
