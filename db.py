from pymongo import MongoClient

# Connect to local MongoDB
client = MongoClient("mongodb://localhost:27017/")

# Select database
db = client["qrmemory"]  # same as what you created in Compass

# Select collection
memories_collection = db["memories"]

# Function to insert data
def insert_memory(data):
    result = memories_collection.insert_one(data)
    return str(result.inserted_id)

# Function to get data by name (or any field)
def get_memory_by_name(name):
    return memories_collection.find_one({"name": name})
