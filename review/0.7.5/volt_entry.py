"""Entry-point candidate for independent packaging review (Windows only)."""
import sys


def role(arguments):
    if arguments == ['--panel']:
        return 'panel'
    if arguments in ([], ['--startup']):
        return 'supervisor'
    raise ValueError('Unsupported VOLT command line')


def main():
    if sys.platform != 'win32':
        raise SystemExit('VOLT requires Windows')
    selected = role(sys.argv[1:])
    if selected == 'panel':
        import volt_panel
    else:
        import volt_supervisor


if __name__ == '__main__':
    main()
