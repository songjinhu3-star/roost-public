//go:build js && wasm

package main

import (
	"crypto/rand"
	"syscall/js"
	"testing"
)

func TestNonExtractableBrowserKeySignsSSH(t *testing.T) {
	// Register callbacks only for this in-memory key; no storage or SSH server is involved.
	wait := func(p js.Value) js.Value {
		ch := make(chan js.Value, 1)
		ok := js.FuncOf(func(_ js.Value, a []js.Value) any { ch <- a[0]; return nil })
		fail := js.FuncOf(func(_ js.Value, _ []js.Value) any { ch <- js.Undefined(); return nil })
		defer ok.Release()
		defer fail.Release()
		p.Call("then", ok, fail)
		v := <-ch
		if !v.Truthy() {
			t.Fatal("WebCrypto operation failed")
		}
		return v
	}
	crypto := js.Global().Get("crypto").Get("subtle")
	key := wait(crypto.Call("generateKey", "Ed25519", false, []any{"sign", "verify"}))
	if key.Get("privateKey").Get("extractable").Bool() {
		t.Fatal("Private key must stay in the browser")
	}
	raw := js.Global().Get("Uint8Array").New(wait(crypto.Call("exportKey", "raw", key.Get("publicKey"))))
	pk := make([]byte, raw.Length())
	js.CopyBytesToGo(pk, raw)
	signer, err := storedSigner(pk, key.Get("privateKey"))
	if err != nil {
		t.Fatal(err)
	}
	challenge := []byte("device-key signing test")
	sig, err := signer.Sign(rand.Reader, challenge)
	if err != nil {
		t.Fatal(err)
	}
	if err = signer.PublicKey().Verify(challenge, sig); err != nil {
		t.Fatal(err)
	}
}
