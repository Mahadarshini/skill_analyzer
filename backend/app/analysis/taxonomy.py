"""
Keyword taxonomy used to detect frameworks, tools, and domains from repo
metadata (names, descriptions, topics, README excerpts). Kept as simple
word-boundary keyword matching - transparent and auditable, unlike a black
box classifier, and good enough as *signal* that we hand to Claude for the
actual reasoning.
"""

FRAMEWORKS_AND_TOOLS = {
    "React": ["react", "react.js", "reactjs", "nextjs", "next.js"],
    "Vue": ["vue", "vue.js", "nuxt"],
    "Angular": ["angular"],
    "Node.js": ["node.js", "nodejs", "express.js", "express"],
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi"],
    "Spring": ["spring boot", "springboot", "spring framework"],
    "TensorFlow": ["tensorflow", "keras"],
    "PyTorch": ["pytorch", "torch"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "OpenCV": ["opencv", "cv2"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Docker": ["docker", "dockerfile", "docker-compose"],
    "Kubernetes": ["kubernetes", "k8s"],
    "AWS": ["aws", "amazon web services", "s3", "ec2", "lambda"],
    "Azure": ["azure"],
    "GCP": ["gcp", "google cloud"],
    "SQL": ["mysql", "postgres", "postgresql", "sqlite", "sql server"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "GraphQL": ["graphql"],
    "Kafka": ["kafka"],
    "RabbitMQ": ["rabbitmq"],
    "Spark": ["apache spark", "pyspark", "spark"],
    "Hadoop": ["hadoop"],
    "Airflow": ["airflow"],
    "LangChain": ["langchain"],
    "LlamaIndex": ["llamaindex", "llama-index", "llama_index"],
    "OpenAI API": ["openai"],
    "Gemini": ["gemini api", "google gemini"],
    "Claude/Anthropic": ["anthropic", "claude api"],
    "Ollama": ["ollama"],
    "GitHub Actions / CI-CD": ["github actions", "ci/cd", "workflow.yml", "gitlab-ci"],
    "Testing": ["pytest", "jest", "unittest", "junit", "testing"],
    "Microservices": ["microservice", "microservices"],
    "REST API": ["rest api", "restful"],
}

# Master DSA topic list used to compute strong / weak / missing topics
# against LeetCode's tagProblemCounts output.
DSA_TOPICS = [
    "Array", "String", "Hash Table", "Sliding Window", "Two Pointers",
    "Binary Search", "Linked List", "Tree", "Binary Tree", "Graph",
    "Depth-First Search", "Breadth-First Search", "Heap (Priority Queue)",
    "Trie", "Segment Tree", "Dynamic Programming", "Greedy", "Backtracking",
    "Union Find", "Bit Manipulation", "Math", "Stack", "Queue", "Recursion",
    "Sorting", "Divide and Conquer", "Binary Indexed Tree",
]

ML_DOMAIN_KEYWORDS = {
    "Computer Vision": ["cv2", "opencv", "image classification", "object detection", "yolo", "cnn"],
    "NLP": ["nlp", "natural language processing", "transformer", "bert", "tokeniz", "sentiment"],
    "LLMs / GenAI": ["llm", "gpt", "rag", "retrieval augmented", "prompt engineering", "fine-tun"],
    "Time Series": ["time series", "forecasting", "arima", "lstm"],
    "Recommendation Systems": ["recommend", "collaborative filtering"],
    "Regression/Classification": ["regression", "classification", "random forest", "xgboost"],
    "Clustering": ["clustering", "k-means", "unsupervised"],
    "Deep Learning": ["deep learning", "neural network", "pytorch", "tensorflow"],
}

# Signals used for heuristic repo maturity classification.
PRODUCTION_SIGNALS = ["dockerfile", ".github", "tests", "test", "ci.yml", "requirements.txt", "package.json"]
