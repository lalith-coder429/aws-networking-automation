import pandas as pd
import matplotlib.pyplot as plt

# --- Deployment Times ---
deploy_df = pd.read_csv("deployment_times.csv")

plt.figure(figsize=(6,4))
plt.bar(deploy_df["Scenario"], deploy_df["DeploymentTimeSeconds"], color="skyblue")
plt.title("Deployment Time Comparison")
plt.ylabel("Time (seconds)")
plt.savefig("deployment_time.png")
plt.close()

# --- Latency ---
latency_df = pd.read_csv("latency.csv")

plt.figure(figsize=(8,5))
for scenario in latency_df["Scenario"].unique():
    subset = latency_df[latency_df["Scenario"] == scenario]
    plt.plot(subset["Source"], subset["Latency_ms"], marker="o", label=scenario)

plt.title("Latency Comparison Across Scenarios")
plt.ylabel("Latency (ms)")
plt.xlabel("Source VPC")
plt.legend()
plt.savefig("latency.png")
plt.close()

# --- Routing Enforcement ---
routing_df = pd.read_csv("routing.csv")

plt.figure(figsize=(6,4))
plt.bar(routing_df["Scenario"], routing_df["SuccessRate"], color="green")
plt.title("Routing Enforcement Success")
plt.ylabel("Success Rate (%)")
plt.savefig("routing.png")
plt.close()

print("Graphs saved: deployment_time.png, latency.png, routing.png")
