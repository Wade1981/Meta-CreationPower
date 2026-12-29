package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"strings"

	"elr.local/cac"
)

func cacCommand() {
	if len(os.Args) < 3 {
		printCACUsage()
		os.Exit(1)
	}
	subcommand := os.Args[2]
	switch subcommand {
	case "state", "close", "open", "confirm", "lock", "incubate":
	default:
		fmt.Printf("Unknown cac subcommand: %s\n", subcommand)
		printCACUsage()
		os.Exit(1)
	}

	containerID := ""
	allow := ""
	ruleFile := ""
	for i := 3; i < len(os.Args); i++ {
		switch os.Args[i] {
		case "--container-id":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --container-id requires a value")
				os.Exit(1)
			}
			containerID = os.Args[i+1]
			i++
		case "--allow":
			if subcommand != "open" {
				fmt.Println("Error: --allow is only valid with 'elr cac open'")
				os.Exit(1)
			}
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --allow requires a comma-separated value")
				os.Exit(1)
			}
			allow = os.Args[i+1]
			i++
		case "--rule-file":
			if subcommand != "open" {
				fmt.Println("Error: --rule-file is only valid with 'elr cac open'")
				os.Exit(1)
			}
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --rule-file requires a path")
				os.Exit(1)
			}
			ruleFile = os.Args[i+1]
			i++
		default:
			fmt.Printf("Error: unknown cac option %s\n", os.Args[i])
			printCACUsage()
			os.Exit(1)
		}
	}
	if containerID == "" {
		fmt.Println("Error: --container-id is required")
		printCACUsage()
		os.Exit(1)
	}

	var rules []cac.RuleDef
	if ruleFile != "" {
		parsed, err := loadCACRules(ruleFile)
		if err != nil {
			fmt.Printf("Error: %v\n", err)
			os.Exit(1)
		}
		rules = parsed
	}

	ensureELRRunning()

	var result map[string]interface{}
	var err error
	if subcommand == "state" {
		result, err = cacStateRequest(containerID)
	} else {
		payload := map[string]interface{}{"container_id": containerID}
		if subcommand == "open" && allow != "" {
			payload["allowlist"] = strings.Split(allow, ",")
		}
		if subcommand == "open" && len(rules) > 0 {
			payload["rules"] = rules
		}
		result, err = sandboxAPIRequest("/api/cac/"+subcommand, payload)
	}
	if err != nil {
		fmt.Printf("Error: %v\n", err)
		if state, ok := result["state"].(string); ok && state != "" {
			fmt.Printf("State remains: %s (revision %.0f)\n", state, toFloat(result["revision"]))
		}
		os.Exit(1)
	}
	printCACSnapshot(result)
}

func toFloat(value interface{}) float64 {
	if number, ok := value.(float64); ok {
		return number
	}
	return 0
}

func cacStateRequest(containerID string) (map[string]interface{}, error) {
	response, err := http.Get("http://localhost:16888/api/cac/state?container_id=" + url.QueryEscape(containerID))
	if err != nil {
		return nil, fmt.Errorf("failed to call ELR runtime API: %v", err)
	}
	defer response.Body.Close()

	var result map[string]interface{}
	if err = json.NewDecoder(response.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("failed to decode API response: %v", err)
	}
	if message, ok := result["error"].(string); ok && message != "" {
		return result, fmt.Errorf("%s", message)
	}
	if response.StatusCode != http.StatusOK {
		return result, fmt.Errorf("ELR runtime API returned status %d", response.StatusCode)
	}
	return result, nil
}

// loadCACRules 读取规则文件，兼容裸数组与 {"rules":[...]} 两种写法。
func loadCACRules(path string) ([]cac.RuleDef, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("read rule file: %v", err)
	}
	var rules []cac.RuleDef
	if err = json.Unmarshal(data, &rules); err != nil {
		var wrapper struct {
			Rules []cac.RuleDef `json:"rules"`
		}
		if wrapErr := json.Unmarshal(data, &wrapper); wrapErr != nil {
			return nil, fmt.Errorf("parse rule file (expect array or {\"rules\":[...]}): %v", err)
		}
		rules = wrapper.Rules
	}
	if len(rules) == 0 {
		return nil, fmt.Errorf("rule file contains no rules")
	}
	return rules, nil
}

func printCACSnapshot(snapshot map[string]interface{}) {
	fmt.Println("ELR CAC Snapshot")
	fmt.Println("================")
	fmt.Printf("%-20s%v\n", "Container:", snapshot["container_id"])
	fmt.Printf("%-20s%v\n", "State:", snapshot["state"])
	fmt.Printf("%-20s%v\n", "Isolation level:", snapshot["isolation_level"])
	fmt.Printf("%-20s%.0f\n", "Revision:", toFloat(snapshot["revision"]))
	fmt.Printf("%-20s%v\n", "Updated at:", snapshot["updated_at"])
	if policy, ok := snapshot["policy"].(map[string]interface{}); ok {
		fmt.Println("Policy:")
		fmt.Printf("  %-18s%v\n", "Default deny:", policy["default_deny"])
		fmt.Printf("  %-18s%v\n", "DNS deny:", policy["dns_deny"])
		fmt.Printf("  %-18s%v\n", "Management deny:", policy["management_deny"])
		fmt.Printf("  %-18s%v\n", "Version:", policy["version"])
		if allowlist, ok := policy["allowlist"].([]interface{}); ok && len(allowlist) > 0 {
			items := make([]string, 0, len(allowlist))
			for _, item := range allowlist {
				items = append(items, fmt.Sprint(item))
			}
			fmt.Printf("  %-18s%s\n", "Allowlist:", strings.Join(items, ", "))
		}
		if rules, ok := policy["rules"].([]interface{}); ok && len(rules) > 0 {
			fmt.Printf("  %-18s%d\n", "Rules:", len(rules))
			for _, item := range rules {
				rule, ok := item.(map[string]interface{})
				if !ok {
					continue
				}
				name := fmt.Sprint(rule["name"])
				action := "deny"
				if matched, ok := rule["action"].(map[string]interface{}); ok {
					if allow, ok := matched["allow"].(bool); ok && allow {
						action = "allow"
					}
				}
				fmt.Printf("    - %-24s%s\n", name, action)
			}
		}
	}
}

func printCACUsage() {
	fmt.Println("Usage:")
	fmt.Println("  elr cac state --container-id <container-id>")
	fmt.Println("  elr cac close --container-id <container-id>")
	fmt.Println("  elr cac open --container-id <container-id> --allow <domain,domain>")
	fmt.Println("  elr cac open --container-id <container-id> --rule-file <path>   (规则文件支持数组或 {\"rules\":[...]})")
	fmt.Println("  elr cac confirm --container-id <container-id>")
	fmt.Println("  elr cac lock --container-id <container-id>")
	fmt.Println("  elr cac incubate --container-id <container-id>")
}
