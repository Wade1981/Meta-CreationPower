package main

import (
	"context"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"
)

// egressCommand 出网门控自检命令入口。
func egressCommand() {
	if len(os.Args) < 3 || os.Args[2] != "selftest" {
		printEgressUsage()
		os.Exit(1)
	}
	host := ""
	port := "443"
	proxy := ""
	target := ""
	for i := 3; i < len(os.Args); i++ {
		switch os.Args[i] {
		case "--host":
			if i+1 < len(os.Args) {
				host = os.Args[i+1]
				i++
			}
		case "--port":
			if i+1 < len(os.Args) {
				port = os.Args[i+1]
				i++
			}
		case "--proxy":
			if i+1 < len(os.Args) {
				proxy = os.Args[i+1]
				i++
			}
		case "--url":
			if i+1 < len(os.Args) {
				target = os.Args[i+1]
				i++
			}
		default:
			fmt.Printf("Error: unknown egress option %s\n", os.Args[i])
			printEgressUsage()
			os.Exit(1)
		}
	}
	if host == "" && target == "" {
		fmt.Println("Error: --host or --url is required")
		printEgressUsage()
		os.Exit(1)
	}

	exitCode := 0
	if host != "" {
		if err := reportDNS(host); err != nil {
			exitCode = 2
		}
		if err := reportDial(host, port); err != nil {
			exitCode = 2
		}
	}
	if target != "" {
		requestURL := target
		if requestURL == "" && host != "" && proxy != "" {
			requestURL = fmt.Sprintf("http://%s:%s/", host, port)
		}
		if err := reportProxyRequest(requestURL, proxy); err != nil {
			exitCode = 3
		}
	}
	os.Exit(exitCode)
}

func reportDNS(host string) error {
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	addresses, err := net.DefaultResolver.LookupHost(ctx, host)
	if err != nil {
		fmt.Printf("dns   %s: FAIL (%v)\n", host, err)
		return err
	}
	fmt.Printf("dns   %s: OK (%s)\n", host, strings.Join(addresses, ","))
	return nil
}

func reportDial(host, port string) error {
	connection, err := net.DialTimeout("tcp", net.JoinHostPort(host, port), 3*time.Second)
	if err != nil {
		fmt.Printf("dial  %s:%s: FAIL (%v)\n", host, port, err)
		return err
	}
	connection.Close()
	fmt.Printf("dial  %s:%s: OK\n", host, port)
	return nil
}

func reportProxyRequest(target, proxy string) error {
	if proxy == "" {
		fmt.Println("proxy: skipped (no --proxy)")
		return nil
	}
	proxyURL, err := url.Parse("http://" + proxy)
	if err != nil {
		fmt.Printf("proxy: FAIL (bad proxy address: %v)\n", err)
		return err
	}
	client := &http.Client{
		Timeout:   5 * time.Second,
		Transport: &http.Transport{Proxy: http.ProxyURL(proxyURL)},
	}
	response, err := client.Get(target)
	if err != nil {
		fmt.Printf("proxy %s -> %s: FAIL (%v)\n", proxy, target, err)
		return err
	}
	defer response.Body.Close()
	fmt.Printf("proxy %s -> %s: HTTP %d\n", proxy, target, response.StatusCode)
	if response.StatusCode != http.StatusOK {
		return fmt.Errorf("unexpected status %d", response.StatusCode)
	}
	return nil
}

func printEgressUsage() {
	fmt.Println("Usage:")
	fmt.Println("  elr egress selftest --host <host> [--port 443]")
	fmt.Println("  elr egress selftest --url <http-url> --proxy <127.0.0.1:port>")
}
