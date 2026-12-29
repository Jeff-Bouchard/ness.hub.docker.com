#!/usr/bin/env bash
# The small server behind the page. Browsers keep spare connections open on which they say nothing:
# none of them may hold up the page or its looks. Also: it answers this computer only, and only what it should.
set -u; cd "$(dirname "$0")/../.."; W="$(mktemp -d)"
sed '$d' poisoner.sh > "$W/parts.sh"; . "$W/parts.sh"
T="$W/t"; mkdir "$T"; L=en NAME=Brave EXT=brave://extensions SHOWN='C:\Users\ann\NESS-Data-Poisoner'; SERVER=""
trap '[ -z "$SERVER" ] || kill "$SERVER" 2>/dev/null; rm -rf "${W:?}"' EXIT
serve || { echo "BAD  the server did not start"; exit 1; }
perl -MIO::Socket::INET -MTime::HiRes=time,sleep -e '
  my ($port, $state, $real) = @ARGV; my $bad = 0; $| = 1;
  sub ok($$) { my ($g, $w) = @_; $bad = 1 unless $g; print(($g ? "ok   " : "BAD  ") . "$w\n"); }
  sub con { IO::Socket::INET->new(PeerAddr => "127.0.0.1", PeerPort => $port, Timeout => 5) }
  sub get { my ($p, $host) = @_; my $a = time; my $c = con() or return ("", 99); $host //= "127.0.0.1:$port";
    print $c "GET $p HTTP/1.1\r\nHost: $host\r\nAccept: */*\r\n\r\n"; local $/; my $x = <$c> // ""; return ($x, time - $a); }
  my ($x, $s) = get("/"); ok($x =~ /200 OK/ && $x =~ m{</html>\s*$} && $s < 1, sprintf "the page, whole, in %.1f s", $s);
  my ($n) = $x =~ /Content-Length: (\d+)/; my ($b) = $x =~ /\r\n\r\n(.*)$/s; ok($n == length $b, "its length is right");
  my @idle = map { con() } 1 .. 3; sleep .3;
  ($x, $s) = get("/"); ok($x =~ m{</html>\s*$} && $s < 1, sprintf "with three silent connections open: the page in %.1f s", $s);
  my $slow = 0; for (1 .. 5) { push @idle, con(); my (undef, $s) = get("/look?1"); my ($y, $s2) = get("/saw?o=" . ($real + 60)); $slow = $s + $s2 if $s + $s2 > $slow; }
  ok($slow < 1, sprintf "a look with a new silent connection each time: %.1f s at most", $slow);
  open(my $h, "<", $state); my $l = <$h>; ok($l =~ /^\d+ on\n$/, "it wrote down what it saw");
  my $half = con(); print $half "GET / HT"; ($x, $s) = get("/look?2"); ok($x =~ /200 OK/ && $s < 1, sprintf "half a request holds up nobody: %.1f s", $s);
  print $half "TP/1.1\r\nHost: 127.0.0.1:$port\r\n\r\n"; { local $/; $x = <$half> // ""; } ok($x =~ m{</html>\s*$}, "  and its other half still gets the page");
  ($x) = get("/", "evil.example"); ok($x =~ /404/, "another name than this computer: nothing");
  ($x) = get("/../state"); ok($x =~ /404/, "another address: nothing");
  my $big = con(); print $big "GET / HTTP/1.1\r\nX: " . ("a" x 70000); { local $/; my $y = <$big>; } ($x) = get("/look?3"); ok($x =~ /200 OK/, "a request without end: it goes on");
  my $here = "$state" =~ s/state$/here/r; my $n = sub { open(my $h, "<", $here) or return -1; my $l = <$h>; $l + 0 };
  my $live = con(); print $live "GET /here HTTP/1.1\r\nHost: 127.0.0.1:$port\r\n\r\n"; my $got = ""; my $a = time; { local $/ = "\n\n"; $got .= <$live> // "" while $got !~ /look.*look/s && time - $a < 6; }
  ok($got =~ m{text/event-stream} && time - $a < 5, sprintf "the open line: a word every 2 s, for tabs in the background (%.1f s)", time - $a);
  ok($n->() == 1, "  it knows that the page is there"); close $live; sleep .5; ok($n->() == 0, "  and within half a second that it is gone");
  ($x) = get("/later"); ok($x =~ m{</html>\s*$}, "the page for a browser that never stopped");
  exit $bad;
' "$(cat "$T/port")" "$T/state" "$(perl -e '$ARGV[0] =~ /([+-])(\d\d)(\d\d)/; print(($1 eq "+" ? -1 : 1) * ($2 * 60 + $3))' -- "$(date +%z)")" || exit 1
# When the terminal is closed nobody may go on answering: the page then says so itself.
bash -c '. "$1/parts.sh"; T="$1/u"; mkdir "$T"; L=en NAME=Brave EXT=x SHOWN=y; serve; echo $SERVER > "$1/pid"; kill -9 $$' _ "$W" 2>/dev/null
sleep 4; if [ -s "$W/pid" ] && ! kill -0 "$(cat "$W/pid")" 2>/dev/null; then echo "ok   the terminal is closed: the server ends too"; else echo "BAD  the server lives on"; kill "$(cat "$W/pid")"; exit 1; fi
# The program that holds the page's line is found by its number, and one that has ended is not taken for running.
( T="$W/v"; mkdir "$T"; serve; port="$(cat "$T/port")"; exec 9<>"/dev/tcp/127.0.0.1/$port"; printf 'GET /here HTTP/1.1\r\nHost: 127.0.0.1:%s\r\n\r\n' "$port" >&9; sleep 1
  me="$BASHPID"; ! windows || me="$(cat "/proc/$BASHPID/winpid")"
  o="$(owner)"; r=0; { [ "$o" = "$me" ] && alive "$o"; } || { echo "BAD  the holder: '$o', not $me"; r=1; }
  if windows; then sleep 60 & n=$!; w="$(cat "/proc/$n/winpid")"; alive "$w" || { echo "BAD  a running program is not found"; r=1; }; kill $n; wait $n 2>/dev/null
  else perl -e 'my $k = fork; if (!$k) { exit 0 } open(my $h, ">", $ARGV[0]); print $h $k; close $h; sleep 3' "$T/dead" & sleep 1; w="$(cat "$T/dead")"; fi
  ! alive "$w" || { echo "BAD  a program that has ended is taken for running"; r=1; }
  kill "$SERVER"; [ $r = 0 ] && echo "ok   it knows which program shows the page, and when that one has ended"; exit $r )
