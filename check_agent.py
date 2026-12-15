from agent import agent

result = agent.invoke(
    {"messages": [{"role": "user", "content": "Who are you?"}]}
)
print(result["messages"][-1].text)
