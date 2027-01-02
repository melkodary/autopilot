// The pieces that every screen is made of.
import {Fragment, type AnchorHTMLAttributes, type ComponentProps, type ReactNode} from 'react'
import {Link} from 'react-router'
import {Icon, type IconName} from './Icon'

/** The name of a screen. It gets the focus when that opens. */
export const Title = ({children, className}: {children: ReactNode, className?: string}) => <h1 id="title" tabIndex={-1} className={className}>{children}</h1>

/** A way to a place on the page. Its `id` is how the focus finds it again. With `aim` it goes to that group of the queue. */
export const To = ({id, to, aim, ...props}: {id: string, to: string, aim?: string} & AnchorHTMLAttributes<HTMLAnchorElement>) =>
  <Link id={id} to={to} state={aim ? {aim} : null} data-aim={aim} {...props} />
/** A link that leaves the page. */
export const Outside = ({to, ...props}: {id: string, to: string} & AnchorHTMLAttributes<HTMLAnchorElement>) => <a href={to} target="_blank" rel="noreferrer" {...props} />

export const Panel = ({className, ...props}: ComponentProps<'section'>) => <section className={`panel ${className ?? ''}`} {...props} />
export const Head = ({name, children}: {name: ReactNode, children?: ReactNode}) => <div className="head"><h2>{name}</h2>{children}</div>
export const Count = ({children}: {children: ReactNode}) => <span className="count">{children}</span>
/** A panel with a list of lines. */
export const List = ({name, more, children}: {name: ReactNode, more?: ReactNode, children: ReactNode}) => <Panel><Head name={name}>{more}</Head><ul className="lines">{children}</ul></Panel>
/** One line of it that goes somewhere. `on` is whether that is open now. */
export const Line = ({id, to, on, children}: {id: string, to: string, on?: boolean, children: ReactNode}) => <li><To id={id} to={to} className="line" aria-current={on ? 'true' : undefined}>{children}</To></li>

export const Small = ({tone = 'soft', children}: {tone?: string, children: ReactNode}) => <p className={`small ${tone}`}>{children}</p>
/** Why something was refused. Nothing without a text. */
export const Refusal = ({text, className = ''}: {text: string | undefined, className?: string}) => text ? <p className={`small red ${className}`} role="alert">{text}</p> : null

/** Names with their values. Those without a value aren't shown. */
export const Facts = ({of}: {of: [name: string, value: ReactNode][]}) => <dl>{of.filter(f => f[1]).map(([name, value]) => <Fact key={name} name={name}>{value}</Fact>)}</dl>
const Fact = ({name, children}: {name: string, children: ReactNode}) => <><dt>{name}</dt><dd>{children}</dd></>

/** A fact with its name above it. Nothing without a value. */
export const Figure = ({name, children}: {name: string, children: ReactNode}) => children ? <div><span className="small soft">{name}</span><span className="mono">{children}</span></div> : null

/** A button that can't be pressed now stays where the keyboard finds it. */
export const Button = ({off, onClick, ...props}: {off?: boolean} & ComponentProps<'button'>) => <button aria-disabled={off ? 'true' : undefined} onClick={off ? undefined : onClick} {...props} />
/** An icon that turns while something is being done. */
export const Busy = ({busy, what}: {busy: boolean, what: IconName}) => <Icon what={busy ? 'spin' : what} className={busy ? 'spin' : undefined} />

/** The one kind of screen for what can't be shown: what is wrong, and a way home. */
export const Wrong = ({children, more}: {children: ReactNode, more?: ReactNode}) => <div className="stack"><Title>This can’t be shown</Title><p>{children}</p>
  <div className="row">{more}<To id="home" to="/" className="key">Back to the overview</To></div></div>
export const Reading = ({what, children}: {what: string, children?: ReactNode}) => <div className="stack"><Title>{what}</Title><p className="soft">{children}</p></div>

/** Puts something between each two of these. */
export const between = (all: ReactNode[], what: (i: number) => ReactNode = i => i < all.length - 1 ? ', ' : ' and ') => all.map((x, i) => <Fragment key={i}>{i ? what(i) : null}{x}</Fragment>)
