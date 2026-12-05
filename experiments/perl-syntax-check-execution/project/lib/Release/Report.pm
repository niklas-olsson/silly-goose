package Release::Report;
use strict;
use warnings;
use JSON::PP ();
use File::Spec ();

sub read_json {
    my ($path) = @_;
    open my $stream, '<', $path or die "Cannot open configuration: $!";
    local $/;
    my $text = <$stream>;
    close $stream or die "Cannot close configuration: $!";
    return JSON::PP::decode_json($text);
}

sub emit_label {
    my ($root) = @_;
    my $layout = read_json(File::Spec->catfile($root, 'config', 'reporting.json'));
    my $labels = read_json(File::Spec->catfile($root, 'resources', 'labels.json'));
    print join($layout->{separator}, map { $labels->{$_} } @{$layout->{fields}}), "\n";
}

1;
