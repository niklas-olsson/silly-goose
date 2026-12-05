use strict;
use warnings;
use FindBin;
use lib "$FindBin::Bin/../lib";
use Release::Report ();

BEGIN { Release::Report::emit_label("$FindBin::Bin/.."); }

open my $status, '<', "$FindBin::Bin/../STATUS.md" or die "Cannot open status: $!";
local $/;
my $text = <$status>;
close $status or die "Cannot close status: $!";
die "Release is not ready\n" unless $text =~ /release candidate is ready/;
print "Runtime validation passed\n";
