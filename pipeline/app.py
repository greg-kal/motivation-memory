"""One local app for exploratory chat, question approval, and blinded evaluation.

python -m pipeline.app --memory ~/memory-study/my-memory --participant p01
"""
from evals.guided import main

if __name__ == '__main__':
    main()
