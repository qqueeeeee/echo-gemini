// Connect a local hassmic Wyoming socket to the Gemini host over pinned TLS.
package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"os"
	"strings"
	"time"
)

type settings struct {
	Host  string
	Pin   string
	Token string
}

func connect(config settings, pin []byte) error {
	dialer := &net.Dialer{Timeout: 8 * time.Second, KeepAlive: 20 * time.Second}
	remote, err := tls.DialWithDialer(dialer, "tcp", config.Host, &tls.Config{
		MinVersion: tls.VersionTLS12,
		// Authentication uses the configured leaf certificate SHA-256 pin.
		InsecureSkipVerify: true,
		VerifyConnection: func(state tls.ConnectionState) error {
			if len(state.PeerCertificates) == 0 {
				return errors.New("server certificate missing")
			}
			actual := sha256.Sum256(state.PeerCertificates[0].Raw)
			if subtle.ConstantTimeCompare(actual[:], pin) != 1 {
				return errors.New("server certificate does not match pin")
			}
			return nil
		},
	})
	if err != nil {
		return err
	}
	defer remote.Close()

	local, err := dialer.Dial("tcp", "127.0.0.1:39167")
	if err != nil {
		return err
	}
	defer local.Close()
	if err := remote.SetDeadline(time.Now().Add(10 * time.Second)); err != nil {
		return err
	}
	if _, err := fmt.Fprintln(remote, config.Token); err != nil {
		return err
	}
	var response [3]byte
	if _, err := io.ReadFull(remote, response[:]); err != nil {
		return err
	}
	if string(response[:]) != "OK\n" {
		return errors.New("host rejected the Echo")
	}
	if err := remote.SetDeadline(time.Time{}); err != nil {
		return err
	}
	log.Print("Connected to Gemini Echo host")
	finished := make(chan error, 2)
	go func() { _, err := io.Copy(remote, local); finished <- err }()
	go func() { _, err := io.Copy(local, remote); finished <- err }()
	return <-finished
}

func main() {
	if len(os.Args) != 2 {
		log.Fatal("usage: gemini-echo-tunnel CONFIG.json")
	}
	data, err := os.ReadFile(os.Args[1])
	if err != nil {
		log.Fatal(err)
	}
	var config settings
	if err := json.Unmarshal(data, &config); err != nil {
		log.Fatal("invalid tunnel configuration")
	}
	pin, err := hex.DecodeString(config.Pin)
	if err != nil || len(pin) != sha256.Size {
		log.Fatal("expected a SHA-256 certificate pin")
	}
	token, err := hex.DecodeString(config.Token)
	if err != nil || len(token) != 32 || strings.ContainsAny(config.Host, "\r\n") {
		log.Fatal("invalid host or authentication token")
	}
	for {
		if err := connect(config, pin); err != nil {
			log.Printf("Connection ended: %v", err)
		}
		time.Sleep(3 * time.Second)
	}
}
