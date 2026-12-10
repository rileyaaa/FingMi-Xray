// SPDX-License-Identifier: GPL-3.0-only
package android.net;
public record IpPrefix(String literal) { @Override public String toString(){return literal;} }
