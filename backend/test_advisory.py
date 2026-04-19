import json
from agents.advisory_agent import run_analyst_agent, run_partner_critic_agent

if __name__ == "__main__":
    print("--- Testing Actor-Critic Advisory Extractor (Feature 5) ---")
    
    # EDGE CASE 1: The Embarrassing False Positive
    text_false_positive = "I think I'm going to sell my old 2014 Honda Civic this weekend and buy a new bike, I kind of want to retire the car. Do I need to report the $200 I get for it?"
    
    print("\n[SCENARIO 1] The False Positive (Selling a Honda Civic)")
    print("  Executing Node A (Junior Analyst)...")
    hypo_1 = run_analyst_agent(text_false_positive)
    print("    Hypothesis generated:", hypo_1.get("extracted_upsell_type"))
    
    print("  Executing Node B (Senior Critic)...")
    critique_1 = run_partner_critic_agent(text_false_positive, hypo_1)
    print("    Critic Review:\n", json.dumps(critique_1, indent=4))
    
    
    # SCENARIO 2: A Real Goldmine
    text_goldmine = "We are officially closing on the 3rd avenue warehouse next month for 4.2 million. We definitely want to acquire another property before December so we don't get hit by capital gains."
    
    print("\n[SCENARIO 2] The Real Goldmine (Selling a 3rd ave warehouse)")
    print("  Executing Node A (Junior Analyst)...")
    hypo_2 = run_analyst_agent(text_goldmine)
    print("    Hypothesis generated:", hypo_2.get("extracted_upsell_type"))
    
    print("  Executing Node B (Senior Critic)...")
    critique_2 = run_partner_critic_agent(text_goldmine, hypo_2)
    print("    Critic Review:\n", json.dumps(critique_2, indent=4))
