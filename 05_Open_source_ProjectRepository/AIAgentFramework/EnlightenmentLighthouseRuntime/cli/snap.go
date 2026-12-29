package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
)

// snapCommand 快照管理命令入口：创建 / 列表 / 派生 / 回滚 / 删除 / 过期回收
func snapCommand() {
	if len(os.Args) < 3 {
		printSnapUsage()
		os.Exit(1)
	}
	subcommand := os.Args[2]
	switch subcommand {
	case "create", "list", "restore", "rollback", "delete", "expire", "baseline", "trip", "status":
	default:
		fmt.Printf("Unknown snap subcommand: %s\n", subcommand)
		printSnapUsage()
		os.Exit(1)
	}

	containerID := ""
	snapshotID := ""
	mode := ""
	name := ""
	reason := ""
	detail := ""
	ttl := int64(0)
	for i := 3; i < len(os.Args); i++ {
		switch os.Args[i] {
		case "--container-id":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --container-id requires a value")
				os.Exit(1)
			}
			containerID = os.Args[i+1]
			i++
		case "--snapshot-id":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --snapshot-id requires a value")
				os.Exit(1)
			}
			snapshotID = os.Args[i+1]
			i++
		case "--mode":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --mode requires full or fs-only")
				os.Exit(1)
			}
			mode = os.Args[i+1]
			i++
		case "--name":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --name requires a value")
				os.Exit(1)
			}
			name = os.Args[i+1]
			i++
		case "--ttl":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --ttl requires seconds")
				os.Exit(1)
			}
			seconds, err := strconv.ParseInt(os.Args[i+1], 10, 64)
			if err != nil || seconds < 0 {
				fmt.Println("Error: --ttl requires a non-negative integer (seconds)")
				os.Exit(1)
			}
			ttl = seconds
			i++
		case "--reason":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --reason requires a value")
				os.Exit(1)
			}
			reason = os.Args[i+1]
			i++
		case "--detail":
			if i+1 >= len(os.Args) {
				fmt.Println("Error: --detail requires a value")
				os.Exit(1)
			}
			detail = os.Args[i+1]
			i++
		default:
			fmt.Printf("Error: unknown snap option %s\n", os.Args[i])
			printSnapUsage()
			os.Exit(1)
		}
	}

	if err := validateSnapArgs(subcommand, containerID, snapshotID); err != nil {
		fmt.Printf("Error: %v\n", err)
		printSnapUsage()
		os.Exit(1)
	}

	ensureELRRunning()

	var result map[string]interface{}
	var err error
	switch subcommand {
	case "list":
		result, err = snapListRequest("/api/sandbox/snapshot", containerID)
	case "status":
		result, err = snapListRequest("/api/sandbox/circuit/state", containerID)
	default:
		payload := map[string]interface{}{}
		if containerID != "" {
			payload["container_id"] = containerID
		}
		if snapshotID != "" {
			payload["snapshot_id"] = snapshotID
		}
		if mode != "" {
			payload["mode"] = mode
		}
		if name != "" {
			payload["name"] = name
		}
		if ttl > 0 {
			payload["ttl_seconds"] = ttl
		}
		if reason != "" {
			payload["reason"] = reason
		}
		if detail != "" {
			payload["detail"] = detail
		}
		result, err = sandboxAPIRequest(snapEndpoint(subcommand), payload)
	}
	if err != nil {
		fmt.Printf("Error: %v\n", err)
		os.Exit(1)
	}
	printSnapResult(subcommand, result)
}

func validateSnapArgs(subcommand, containerID, snapshotID string) error {
	switch subcommand {
	case "create", "baseline", "trip", "status":
		if containerID == "" {
			return fmt.Errorf("--container-id is required")
		}
	case "restore", "rollback", "delete":
		if snapshotID == "" {
			return fmt.Errorf("--snapshot-id is required")
		}
	}
	return nil
}

func snapEndpoint(subcommand string) string {
	switch subcommand {
	case "create":
		return "/api/sandbox/snapshot"
	case "restore":
		return "/api/sandbox/snapshot/restore"
	case "rollback":
		return "/api/sandbox/rollback"
	case "delete":
		return "/api/sandbox/snapshot/delete"
	case "baseline":
		return "/api/sandbox/circuit/baseline"
	case "trip":
		return "/api/sandbox/circuit/trip"
	default:
		return "/api/sandbox/snapshot/expire"
	}
}

// snapListRequest 查询类子命令走 GET，container_id 为空表示全量
func snapListRequest(endpoint, containerID string) (map[string]interface{}, error) {
	target := "http://localhost:16888" + endpoint
	if containerID != "" {
		target += "?container_id=" + url.QueryEscape(containerID)
	}
	response, err := http.Get(target)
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

func printSnapResult(subcommand string, result map[string]interface{}) {
	if subcommand == "list" {
		items, _ := result["snapshots"].([]interface{})
		if len(items) == 0 {
			fmt.Println("No snapshots.")
			return
		}
		fmt.Printf("%-34s%-20s%-10s%-10s%-10s%s\n", "ID", "CONTAINER", "MODE", "STATE", "SIZE(MB)", "CREATED")
		for _, item := range items {
			snapshot, ok := item.(map[string]interface{})
			if !ok {
				continue
			}
			fmt.Printf("%-34v%-20v%-10v%-10v%-10.1f%v\n",
				snapshot["id"], snapshot["container"], snapshot["mode"], snapshot["state"],
				toFloat(snapshot["size_bytes"])/1024/1024, snapshot["created_at"])
		}
		return
	}
	if subcommand == "status" {
		fmt.Printf("Container: %v\n", result["container_id"])
		fmt.Printf("CAC state: %v (revision %.0f, isolation %v)\n", result["state"], toFloat(result["revision"]), result["isolation_level"])
		if policy, ok := result["policy"].(map[string]interface{}); ok {
			fmt.Printf("Trigger policy: deny threshold %.0f within %.0f seconds\n", toFloat(policy["deny_threshold"]), toFloat(policy["window_seconds"]))
		}
		if baseline, ok := result["baseline"].(map[string]interface{}); ok {
			fmt.Printf("Baseline S0: %v\n", baseline["id"])
		} else {
			fmt.Println("Baseline S0: none (run 'elr snap baseline --container-id <id>' before arming)")
		}
		return
	}
	if subcommand == "baseline" {
		if baseline, ok := result["baseline"].(map[string]interface{}); ok {
			fmt.Printf("Baseline S0: %v (mode %v)\n", baseline["id"], baseline["mode"])
		}
		return
	}
	if subcommand == "trip" {
		circuit, _ := result["result"].(map[string]interface{})
		fmt.Printf("Trip: froze=%v rolled_back=%v degraded=%v\n", circuit["froze"], circuit["rolled_back"], circuit["degraded"])
		if evidence, ok := circuit["evidence"].(string); ok && evidence != "" {
			fmt.Printf("Evidence snapshot: %s\n", evidence)
		}
		if baseline, ok := circuit["baseline"].(string); ok && baseline != "" {
			fmt.Printf("Rolled back to: %s\n", baseline)
		}
		if steps, ok := circuit["steps"].([]interface{}); ok {
			for _, item := range steps {
				step, ok := item.(map[string]interface{})
				if !ok {
					continue
				}
				fmt.Printf("  %-10v%-8v%v\n", step["name"], step["status"], step["detail"])
			}
		}
		return
	}
	if subcommand == "expire" {
		reclaimed, _ := result["reclaimed"].([]interface{})
		fmt.Printf("Reclaimed %d expired snapshot(s).\n", len(reclaimed))
		for _, item := range reclaimed {
			fmt.Printf("  %v\n", item)
		}
		return
	}
	if subcommand == "restore" {
		fmt.Printf("Derived sandbox: %v (from %v, cold start)\n", result["container_id"], result["snapshot_id"])
		return
	}
	if snapshot, ok := result["snapshot"].(map[string]interface{}); ok {
		fmt.Printf("Snapshot created: %v (mode %v, state %v)\n", snapshot["id"], snapshot["mode"], snapshot["state"])
		if expires, ok := snapshot["expires_at"].(string); ok && expires != "" {
			fmt.Printf("Expires at: %s\n", expires)
		}
		return
	}
	fmt.Printf("%s: done\n", strings.ToUpper(subcommand))
}

func printSnapUsage() {
	fmt.Println("Usage:")
	fmt.Println("  elr snap create --container-id <container-id> [--mode full|fs-only] [--name <name>] [--ttl <seconds>]")
	fmt.Println("  elr snap list [--container-id <container-id>]")
	fmt.Println("  elr snap restore --snapshot-id <snapshot-id>    (派生新沙箱，冷启动)")
	fmt.Println("  elr snap rollback --snapshot-id <snapshot-id>   (仅 full 快照可原地回滚)")
	fmt.Println("  elr snap delete --snapshot-id <snapshot-id>")
	fmt.Println("  elr snap expire                                  (回收已过期且无存活派生的快照)")
	fmt.Println("  elr snap baseline --container-id <container-id>  (建立 S0 基线快照)")
	fmt.Println("  elr snap trip --container-id <container-id> [--reason <reason>] [--detail <text>]  (冻结→取证→回滚)")
	fmt.Println("  elr snap status --container-id <container-id>    (查看熔断状态与基线)")
}
