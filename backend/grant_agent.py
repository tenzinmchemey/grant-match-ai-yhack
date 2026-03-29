# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    profile = {
        "name": "AquaGen Technologies",
        "industry": "Clean Energy",
        "stage": "Seed",
        "mission": "We develop affordable hydrogen fuel cell systems for small commercial vehicles, reducing fleet emissions by 80%.",
        "use_of_funds": "R&D, prototyping, and hiring 3 engineers",
        "location": "California",
        "employees": "7",
        "revenue": "$0 (pre-revenue)",
    }

    # Run the pipeline
    grants = run_grant_agent(profile)
    print_results(grants)

    # Save results to JSON safely in the current directory
    output = []
    for g in grants:
        output.append({
            "title": g.title,
            "provider": g.provider,
            "amount": g.amount,
            "deadline": g.deadline,
            "description": g.description,
            "eligibility": g.eligibility,
            "apply_url": g.apply_url,
            "scrape_status": g.scrape_status,
            "form_fields": [
                {
                    "label": f.label,
                    "type": f.field_type,
                    "required": f.required,
                    "options": f.options,
                }
                for f in g.form_fields
            ],
            "ai_answers": getattr(g, '_answers', {}),
        })

    # Fixed: Saves to the local folder instead of a hardcoded Linux path
    output_path = os.path.join(os.path.dirname(__file__), "grant_results.json")
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n💾 Results saved to {output_path}")